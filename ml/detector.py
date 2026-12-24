"""CityMind gerçek zamanlı / yığın (streaming & batch) anomali tespiti motoru.

Her `(sensor_id, metric_name)` çifti için sınırlı kayan pencere (`collections.deque`)
tutar; soğuk başlangıç koruması, sayısal güvenlik (`None`/`NaN`/`Inf`), hibrit
eğilimden sapma skoru (ADR-0006) ve taban penceresi zehirlenme koruması sağlar.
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
_MIN_SCALE = 1e-3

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
        self._streaks: dict[tuple[str, str], list[float]] = {}

    def reset(self) -> None:
        """Tüm `(sensor_id, metric_name)` kayan pencerelerini temizler."""
        self._windows.clear()
        self._streaks.clear()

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
                oldest = next(iter(self._windows))
                del self._windows[oldest]
                self._streaks.pop(oldest, None)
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

        # Sızıntısız (causal) beklenti: yeni değer pencereye girmeden hesaplanır (ADR-0006)
        expected, scale = self._fit_trend(window)
        score = abs(parsed_value - expected) / scale
        is_anomaly = score >= self.config.threshold

        # Anomaliler eğilimi bozmasın diye pencereye eklenmez. Art arda sürerse
        # serinin yeni bir düzeye geçtiği kabul edilir.
        if is_anomaly:
            streak = self._streaks.setdefault(key, [])
            streak.append(parsed_value)
            if len(streak) >= self.config.reset_after:
                window.clear()
                window.extend(streak)
                del self._streaks[key]
        else:
            self._streaks.pop(key, None)
            window.append(parsed_value)

        severity = self._map_severity(score=score, is_anomaly=is_anomaly)
        if is_anomaly:
            direction = "Ani yükseliş" if parsed_value > expected else "Ani düşüş"
            reason = f"{direction} tespit edildi (skor={score:.2f}, beklenen={expected:.2f})"
        else:
            reason = f"Normal aralıkta gözlem (skor={score:.2f}, beklenen={expected:.2f})"

        return AnomalyResult(
            event_id=event_id,
            sensor_id=sensor_id,
            zone_id=zone_id,
            sensor_type=sensor_type,
            metric_name=metric_name,
            value=parsed_value,
            baseline_mean=round(expected, 4),
            score=round(score, 4),
            is_anomaly=is_anomaly,
            severity=severity,
            reason=reason,
            detected_at=detected_at,
        )

    def _fit_trend(self, window: deque[float]) -> tuple[float, float]:
        """Pencereye doğru uydurur; sıradaki beklenen değeri ve sapma ölçeğini döndürür."""
        samples = np.asarray(window, dtype=np.float64)
        steps = np.arange(len(samples), dtype=np.float64)
        centered = steps - steps.mean()
        slope = float(centered @ (samples - samples.mean()) / (centered @ centered))
        fitted = samples.mean() + slope * centered
        expected = float(samples.mean() + slope * (len(samples) - steps.mean()))
        residuals = samples - fitted
        mad = float(np.median(np.abs(residuals - np.median(residuals))))
        scale = max(
            _MAD_CONSISTENCY_SCALE * mad,
            self.config.relative_floor * abs(float(np.median(samples))),
            _MIN_SCALE,
        )
        return expected, scale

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
