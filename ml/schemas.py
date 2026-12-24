"""CityMind ML anomali tespiti yapılandırma ve çıktı şemaları.

Bu modül, `contracts/telemetry_schema.json` (v1.0.0) veri kontratıyla
birebir uyumlu Pydantic v2 modellerini tanımlar.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SensorType = Literal["traffic", "air_quality", "energy"]
Severity = Literal["none", "low", "medium", "high", "critical"]

UUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
IDENTIFIER_PATTERN = r"^[A-Za-z0-9._:-]+$"
UTC_TIMESTAMP_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,9})?(Z|\+00:00)$"

REQUIRED_SEVERITY_LEVELS: tuple[str, ...] = ("low", "medium", "high", "critical")

DEFAULT_SEVERITY_THRESHOLDS: dict[str, float] = {
    "low": 8.0,
    "medium": 12.0,
    "high": 16.0,
    "critical": 24.0,
}


class DetectorConfig(BaseModel):
    """Kayan pencere tabanlı akış anomali dedektörü yapılandırması."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    window_size: int = Field(
        default=12,
        ge=3,
        le=1_000,
        description="Eğilimin uydurulduğu, serinin son normal gözlem sayısı.",
    )
    min_samples: int = Field(
        default=8,
        ge=3,
        description="Alarm üretmeden önce gereken örnek sayısı (soğuk başlangıç eşiği).",
    )
    threshold: float = Field(
        default=8.0,
        gt=0.0,
        allow_inf_nan=False,
        description="Anomali karar eşiği: beklenen değerden sapma / ölçek.",
    )
    relative_floor: float = Field(
        default=0.05,
        gt=0.0,
        allow_inf_nan=False,
        description="Ölçeğin alt sınırı, pencere medyanına oranla.",
    )
    reset_after: int = Field(
        default=5,
        ge=2,
        description="Art arda bu kadar alarm yeni düzey sayılır ve pencere yeniden kurulur.",
    )
    max_series: int = Field(
        default=10_000,
        ge=1,
        description="Bellekte tutulan en fazla (sensor_id, metric_name) serisi. Aşılınca en eski güncellenen silinir.",
    )
    severity_thresholds: dict[str, float] = Field(
        default_factory=lambda: dict(DEFAULT_SEVERITY_THRESHOLDS),
        description="Anomali skorunu 'low', 'medium', 'high', 'critical' önem derecelerine eşleyen alt sınırlar.",
    )

    @field_validator("severity_thresholds")
    @classmethod
    def _validate_severity_thresholds(cls, value: dict[str, float]) -> dict[str, float]:
        if not isinstance(value, dict):
            raise ValueError("severity_thresholds bir sözlük (dict[str, float]) olmalıdır.")

        allowed_keys = set(REQUIRED_SEVERITY_LEVELS) | {"none"}
        unknown_keys = set(value.keys()) - allowed_keys
        if unknown_keys:
            raise ValueError(f"Geçersiz önem seviyesi anahtarları: {sorted(unknown_keys)}")

        merged = dict(DEFAULT_SEVERITY_THRESHOLDS)
        for level in REQUIRED_SEVERITY_LEVELS:
            if level in value:
                raw_threshold = float(value[level])
                if not math.isfinite(raw_threshold) or raw_threshold <= 0.0:
                    raise ValueError(f"'{level}' eşiği pozitif ve sonlu bir sayı olmalıdır.")
                merged[level] = raw_threshold

        if not (merged["low"] <= merged["medium"] <= merged["high"] <= merged["critical"]):
            raise ValueError(
                "severity_thresholds değerleri 'low <= medium <= high <= critical' sıralamasında olmalıdır."
            )
        return merged

    @model_validator(mode="after")
    def _validate_window_bounds(self) -> DetectorConfig:
        if self.min_samples > self.window_size:
            raise ValueError(
                f"min_samples ({self.min_samples}) değeri window_size ({self.window_size}) değerinden büyük olamaz."
            )
        return self


class AnomalyResult(BaseModel):
    """`contracts/telemetry_schema.json` `$defs.AnomalyResult` ile birebir uyumlu anomali analiz çıktısı."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(
        ...,
        pattern=UUID_PATTERN,
        description="Analiz edilen telemetri olayının UUID kimliği.",
    )
    sensor_id: str = Field(
        ...,
        min_length=1,
        max_length=128,
        pattern=IDENTIFIER_PATTERN,
        description="İlgili sensör kimliği.",
    )
    zone_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        pattern=IDENTIFIER_PATTERN,
        description="İlgili şehir bölgesi kimliği.",
    )
    sensor_type: SensorType = Field(
        ...,
        description="İlgili sensör alan türü ('traffic' | 'air_quality' | 'energy').",
    )
    metric_name: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Analiz edilen veya anomalinin tetiklendiği metrik adı.",
    )
    value: float = Field(
        ...,
        allow_inf_nan=False,
        description="Ölçülen metrik değeri.",
    )
    baseline_mean: float | None = Field(
        default=None,
        allow_inf_nan=False,
        description="Kayan pencere taban çizgisi ortalaması; soğuk başlangıçta None olabilir.",
    )
    score: float = Field(
        ...,
        allow_inf_nan=False,
        description="Model anomali skoru (mutlak Z-skoru veya düzeltilmiş MAD skoru).",
    )
    is_anomaly: bool = Field(
        ...,
        description="Olayın anomali olarak sınıflandırılıp sınıflandırılmadığı.",
    )
    severity: Severity = Field(
        ...,
        description="Anomali önem derecesi ('none' | 'low' | 'medium' | 'high' | 'critical').",
    )
    reason: str = Field(
        ...,
        min_length=1,
        max_length=512,
        description="İnsan tarafından okunabilir Türkçe anomali açıklama metni.",
    )
    detected_at: str = Field(
        ...,
        pattern=UTC_TIMESTAMP_PATTERN,
        description="Anomali tespitinin yapıldığı zaman damgası (ISO-8601 UTC).",
    )

    @model_validator(mode="after")
    def _validate_severity_consistency(self) -> AnomalyResult:
        if not self.is_anomaly and self.severity != "none":
            raise ValueError("Kontrat tutarlılık kuralı ihlali: is_anomaly=False iken severity 'none' olmalıdır.")
        if self.is_anomaly and self.severity == "none":
            raise ValueError(
                "Kontrat tutarlılık kuralı ihlali: is_anomaly=True iken severity "
                "'low', 'medium', 'high' veya 'critical' olmalıdır."
            )
        return self
