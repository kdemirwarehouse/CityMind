"""CityMind gerçek zamanlı / yığın (streaming & batch) anomali tespiti motoru.

Her `(sensor_id, metric_name)` çifti için sınırlı kayan pencere (`collections.deque`)
tutar; soğuk başlangıç koruması, sayısal güvenlik (`None`/`NaN`/`Inf`), hibrit
Z-score + MAD (Median Absolute Deviation) skorlaması ve taban penceresi zehirlenme
koruması sağlar.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Mapping
from datetime import datetime, timezone
import math
import re
from typing import Any
import uuid

import numpy as np

from ml.schemas import (
    IDENTIFIER_PATTERN,
    UUID_PATTERN,
    AnomalyResult,
    DetectorConfig,
    SensorType,
    Severity,
)

_UUID_RE = re.compile(UUID_PATTERN)
_IDENTIFIER_RE = re.compile(IDENTIFIER_PATTERN)
_INVALID_ID_CHARS_RE = re.compile(r"[^A-Za-z0-9._:-]+")

# Standart normal dağılım için tutarlı ölçek katsayıları
_MAD_CONSISTENCY_SCALE = 1.4826
_IQR_CONSISTENCY_SCALE = 0.7413
_EPSILON = 1e-9

_METRIC_TO_SENSOR_TYPE: dict[str, SensorType] = {
    "congestion_index": "traffic",
    "avg_speed_kmh": "traffic",
    "vehicle_count": "traffic",
    "pm25_ug_m3": "air_quality",
    "co2_ppm": "air_quality",
    "aqi": "air_quality",
    "load_kw": "energy",
    "voltage_v": "energy",
    "renewable_ratio": "energy",
}


class StreamingAnomalyDetector:
    """Çoklu sensör ve metrik akışları için durum bilgili (stateful) anomali dedektörü."""

    def __init__(self, config: DetectorConfig | None = None) -> None:
        self.config: DetectorConfig = config if config is not None else DetectorConfig()
        self._windows: dict[tuple[str, str], deque[float]] = {}

    def reset(self) -> None:
        """Tüm `(sensor_id, metric_name)` kayan pencerelerini temizler."""
        self._windows.clear()

    def get_window_values(self, sensor_id: str, metric_name: str) -> list[float]:
        """Belirtilen `(sensor_id, metric_name)` penceresindeki mevcut örneklerin kopyasını döndürür."""
        window = self._windows.get((sensor_id, metric_name))
        return list(window) if window is not None else []

    def evaluate_event(self, event: dict[str, Any]) -> list[AnomalyResult]:
        """Tek bir telemetri olayındaki tüm metrikleri değerlendirir ve `AnomalyResult` listesi döndürür.

        Eksik alanlar, `None`, `NaN`, `Inf` veya sayısal olmayan metrik değerleri
        çökmeksizin güvenli biçimde işlenir ve taban penceresine eklenmez.
        """
        if not isinstance(event, Mapping):
            return []

        raw_metrics = event.get("metrics")
        if not isinstance(raw_metrics, Mapping) or len(raw_metrics) == 0:
            return []

        event_id = self._normalize_event_id(event.get("event_id"))
        sensor_id = self._normalize_identifier(event.get("sensor_id"), default="unknown-sensor", max_len=128)
        zone_id = self._normalize_identifier(event.get("zone_id"), default="unknown-zone", max_len=64)
        sensor_type = self._resolve_sensor_type(event.get("sensor_type"), raw_metrics)
        detected_at = self._utc_now_iso()

        results: list[AnomalyResult] = []
        for raw_metric_name, raw_value in raw_metrics.items():
            metric_name = str(raw_metric_name).strip()[:64] if raw_metric_name is not None else ""
            if not metric_name:
                continue

            result = self._evaluate_single_metric(
                event_id=event_id,
                sensor_id=sensor_id,
                zone_id=zone_id,
                sensor_type=sensor_type,
                metric_name=metric_name,
                raw_value=raw_value,
                detected_at=detected_at,
            )
            results.append(result)

        return results

    def evaluate_batch(self, events: list[dict[str, Any]]) -> list[AnomalyResult]:
        """Telemetri olayları yığınını sırayla değerlendirir ve düzleştirilmiş sonuç listesi döndürür."""
        if not events:
            return []

        batch_results: list[AnomalyResult] = []
        for event in events:
            batch_results.extend(self.evaluate_event(event))
        return batch_results

    def _evaluate_single_metric(
        self,
        *,
        event_id: str,
        sensor_id: str,
        zone_id: str,
        sensor_type: SensorType,
        metric_name: str,
        raw_value: Any,
        detected_at: str,
    ) -> AnomalyResult:
        key = (sensor_id, metric_name)
        window = self._windows.get(key)
        if window is None:
            window = deque(maxlen=self.config.window_size)
            if len(self._windows) >= self.config.max_series:
                del self._windows[next(iter(self._windows))]
        else:
            del self._windows[key]
        # Sözlük sırası son güncellemeyi izler; ilk anahtar en uzun süredir sessiz olandır.
        self._windows[key] = window

        parsed_value, invalid_reason = self._parse_numeric_value(raw_value)
        if parsed_value is None:
            current_baseline = (
                round(float(np.mean(window)), 4) if len(window) >= self.config.min_samples else None
            )
            return AnomalyResult(
                event_id=event_id,
                sensor_id=sensor_id,
                zone_id=zone_id,
                sensor_type=sensor_type,
                metric_name=metric_name,
                value=0.0,
                baseline_mean=current_baseline,
                score=0.0,
                is_anomaly=False,
                severity="none",
                reason=invalid_reason or "Geçersiz metrik değeri atlandı; taban penceresi korundu.",
                detected_at=detected_at,
            )

        # Soğuk başlangıç (warm-up) koruması: yeterli geçmiş toplanana kadar alarm üretilmez
        if len(window) < self.config.min_samples:
            window.append(parsed_value)
            return AnomalyResult(
                event_id=event_id,
                sensor_id=sensor_id,
                zone_id=zone_id,
                sensor_type=sensor_type,
                metric_name=metric_name,
                value=parsed_value,
                baseline_mean=None,
                score=0.0,
                is_anomaly=False,
                severity="none",
                reason=(
                    f"Soğuk başlangıç aşaması ({len(window)}/{self.config.min_samples} örnek); "
                    "taban çizgisi oluşturuluyor."
                ),
                detected_at=detected_at,
            )

        # Sızıntısız (causal) taban istatistikleri: yeni değer eklenmeden önceki pencere kullanılır
        samples = np.asarray(window, dtype=np.float64)
        mean = float(np.mean(samples))
        std = float(np.std(samples, ddof=1))
        median = float(np.median(samples))
        mad = float(np.median(np.abs(samples - median)))
        q25, q75 = np.percentile(samples, [25.0, 75.0])
        iqr = float(q75 - q25)

        score, is_anomaly, method = self._compute_hybrid_score(
            samples=samples,
            value=parsed_value,
            mean=mean,
            std=std,
            median=median,
            mad=mad,
            iqr=iqr,
        )

        # Pencere zehirlenme koruması: anomali olarak işaretlenen aşırı değerler taban penceresine eklenmez
        if not is_anomaly:
            window.append(parsed_value)

        severity = self._map_severity(score=score, is_anomaly=is_anomaly)
        reason = self._build_reason(
            value=parsed_value,
            mean=mean,
            median=median,
            score=score,
            is_anomaly=is_anomaly,
            method=method,
        )

        return AnomalyResult(
            event_id=event_id,
            sensor_id=sensor_id,
            zone_id=zone_id,
            sensor_type=sensor_type,
            metric_name=metric_name,
            value=parsed_value,
            baseline_mean=round(mean, 4),
            score=round(score, 4),
            is_anomaly=is_anomaly,
            severity=severity,
            reason=reason,
            detected_at=detected_at,
        )

    def _compute_hybrid_score(
        self,
        *,
        samples: np.ndarray,
        value: float,
        mean: float,
        std: float,
        median: float,
        mad: float,
        iqr: float,
    ) -> tuple[float, bool, str]:
        """Kayan Z-skoru ve sıfır varyans / aykırı değer baskınlığında MAD hibrit skorunu hesaplar."""
        zero_var_floor = max(abs(median) * 0.02, 1e-3)

        # 1. Durum: Sıfır varyanslı (sabit) pencere -> MAD / ölçek tabanlı fallback
        if std <= _EPSILON:
            diff = abs(value - median)
            if diff <= _EPSILON:
                return 0.0, False, "mad"
            mad_score = diff / zero_var_floor
            return mad_score, mad_score >= self.config.mad_threshold, "mad"

        # 2. Durum: Varyanslı pencere -> Z-score + dayanıklı MAD ölçeği
        z_score = abs(value - mean) / std

        if mad > _EPSILON:
            raw_robust_sigma = _MAD_CONSISTENCY_SCALE * mad
        elif iqr > _EPSILON:
            raw_robust_sigma = _IQR_CONSISTENCY_SCALE * iqr
        else:
            raw_robust_sigma = zero_var_floor

        # Pencerede aykırı değer baskınlığı olması için hem pencere içinde medyandan aşırı
        # sapan kirletici örnek(ler) bulunmalı hem de std dayanıklı ölçeğe göre şişmiş olmalıdır.
        max_window_deviation = float(np.max(np.abs(samples - median)))
        has_window_contaminant = max_window_deviation >= (self.config.mad_threshold * raw_robust_sigma)
        outlier_dominated = has_window_contaminant and (std > (2.0 * raw_robust_sigma))

        if outlier_dominated:
            effective_robust_sigma = max(raw_robust_sigma, zero_var_floor * 0.1, 1e-6)
        else:
            # Temiz pencerede küçük örneklem MAD daralmasının yanlış alarm üretmesini engeller
            effective_robust_sigma = max(raw_robust_sigma, std)

        mad_score = abs(value - median) / effective_robust_sigma

        z_triggered = z_score >= self.config.z_threshold
        mad_triggered = mad_score >= self.config.mad_threshold
        is_anomaly = z_triggered or mad_triggered

        if outlier_dominated:
            if mad_triggered and (not z_triggered or mad_score >= z_score):
                return mad_score, True, "mad"
            if z_triggered:
                return z_score, True, "z"
            return mad_score, False, "mad"

        if z_triggered:
            return z_score, True, "z"
        if mad_triggered:
            return mad_score, True, "mad"
        return z_score, False, "z"

    def _map_severity(self, *, score: float, is_anomaly: bool) -> Severity:
        """Skoru kontrat uyumlu önem derecesine ('none' | 'low' | 'medium' | 'high' | 'critical') eşler."""
        if not is_anomaly:
            return "none"

        thresholds = self.config.severity_thresholds
        if score >= thresholds["critical"]:
            return "critical"
        if score >= thresholds["high"]:
            return "high"
        if score >= thresholds["medium"]:
            return "medium"
        return "low"

    @staticmethod
    def _build_reason(
        *,
        value: float,
        mean: float,
        median: float,
        score: float,
        is_anomaly: bool,
        method: str,
    ) -> str:
        """İnsan tarafından okunabilir Türkçe analiz gerekçesi üretir."""
        if is_anomaly:
            reference = median if method == "mad" else mean
            direction = "Ani yükseliş" if value >= reference else "Ani düşüş"
            if method == "mad":
                return (
                    f"{direction} tespit edildi "
                    f"(MAD skoru={score:.2f}, medyan={median:.2f}, taban={mean:.2f})"
                )
            return f"{direction} tespit edildi (z={score:.2f}, taban={mean:.2f})"

        if method == "mad":
            return f"Normal aralıkta gözlem (MAD skoru={score:.2f}, taban={mean:.2f})"
        return f"Normal aralıkta gözlem (z={score:.2f}, taban={mean:.2f})"

    @staticmethod
    def _parse_numeric_value(raw_value: Any) -> tuple[float | None, str | None]:
        """Değerin sonlu bir gerçek sayı olup olmadığını doğrular; değilse Türkçe açıklama döndürür."""
        if raw_value is None:
            return None, "Eksik metrik değeri (None) tespit edildi; analiz atlandı ve taban penceresi korundu."

        if isinstance(raw_value, bool):
            return (
                None,
                "Sayısal olmayan mantıksal değer (bool) tespit edildi; analiz atlandı ve taban penceresi korundu.",
            )

        if isinstance(raw_value, (int, float, np.number)):
            numeric = float(raw_value)
            if math.isnan(numeric):
                return (
                    None,
                    "Geçersiz sayısal değer (NaN) tespit edildi; analiz atlandı ve taban penceresi korundu.",
                )
            if math.isinf(numeric):
                return (
                    None,
                    "Geçersiz sonsuz değer (Inf) tespit edildi; analiz atlandı ve taban penceresi korundu.",
                )
            return numeric, None

        preview = str(raw_value)
        if len(preview) > 24:
            preview = preview[:24] + "..."
        return (
            None,
            f"Sayısal olmayan metrik değeri ({type(raw_value).__name__}: {preview!r}) atlandı; "
            "taban penceresi korundu.",
        )

    @staticmethod
    def _normalize_event_id(raw_event_id: Any) -> str:
        if isinstance(raw_event_id, str) and _UUID_RE.match(raw_event_id):
            return raw_event_id
        if raw_event_id is None or str(raw_event_id).strip() == "":
            return str(uuid.uuid4())
        return str(uuid.uuid5(uuid.NAMESPACE_OID, str(raw_event_id)))

    @staticmethod
    def _normalize_identifier(raw_identifier: Any, *, default: str, max_len: int) -> str:
        if isinstance(raw_identifier, str):
            trimmed = raw_identifier.strip()[:max_len]
            if trimmed and _IDENTIFIER_RE.match(trimmed):
                return trimmed
            sanitized = _INVALID_ID_CHARS_RE.sub("_", trimmed).strip("_")[:max_len]
            if sanitized and _IDENTIFIER_RE.match(sanitized):
                return sanitized
        return default

    @staticmethod
    def _resolve_sensor_type(raw_sensor_type: Any, metrics: Mapping[str, Any]) -> SensorType:
        if raw_sensor_type in ("traffic", "air_quality", "energy"):
            return raw_sensor_type
        for metric_key in metrics:
            inferred = _METRIC_TO_SENSOR_TYPE.get(str(metric_key))
            if inferred is not None:
                return inferred
        return "traffic"

    @staticmethod
    def _utc_now_iso() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
