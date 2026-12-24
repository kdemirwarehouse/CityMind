"""CityMind Backend veri kontratları ve Pydantic v2 şema modelleri.

Bu modül, `contracts/telemetry_schema.json` (v1.0.0) spesifikasyonundaki tüm alan,
tip, aralık, regex ve çapraz alan tutarlılık kurallarını uygular.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

# Kontrat sabitleri ve düzenli ifadeler
SCHEMA_VERSION = "1.0.0"
UUID_PATTERN = (
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
IDENTIFIER_PATTERN = r"^[A-Za-z0-9._:-]+$"
UTC_TIMESTAMP_REGEX = re.compile(
    r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|\+00:00)$"
)

SensorType = Literal["traffic", "air_quality", "energy"]
Severity = Literal["none", "low", "medium", "high", "critical"]


def utc_now_iso() -> str:
    """Geçerli UTC zamanını kontrat uyumlu ISO-8601 ('Z' son ekli) dizge olarak döndürür."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_utc_timestamp(value: str) -> datetime:
    """ISO-8601 UTC zaman damgasını doğrular ve timezone-aware `datetime` nesnesine çevirir."""
    if not isinstance(value, str):
        raise ValueError("Zaman damgası metin (ISO-8601 UTC string) olmalıdır.")

    match = UTC_TIMESTAMP_REGEX.match(value)
    if not match:
        raise ValueError(
            "Zaman damgası ISO-8601 UTC formatında olmalı ve 'Z' veya '+00:00' ile bitmelidir."
        )

    base_part, frac_part, tz_part = match.groups()
    # Python datetime mikrosaniye (6 basamak) desteklediği için nanosaniye varsa kırpılır
    normalized_frac = f".{frac_part[:6]}" if frac_part else ""
    normalized_tz = "+00:00" if tz_part == "Z" else tz_part
    try:
        dt = datetime.fromisoformat(f"{base_part}{normalized_frac}{normalized_tz}")
    except ValueError as exc:
        raise ValueError(f"Geçersiz takvim tarihi veya saati: {value}") from exc

    return dt.astimezone(timezone.utc)


def _validate_utc_timestamp_str(value: Any) -> str:
    """Pydantic alanı için ISO-8601 UTC zaman damgasını doğrular ve orijinal dizgeyi korur."""
    if not isinstance(value, str):
        raise ValueError("Zaman damgası metin (ISO-8601 UTC string) olmalıdır.")
    parse_utc_timestamp(value)
    return value


def _reject_bool_or_str_for_float(value: Any) -> Any:
    """Sayısal float alanlarına boolean veya metin değerlerin zorla dönüştürülmesini engeller."""
    if isinstance(value, (bool, str, bytes)):
        raise ValueError("Sayısal metrik alanı boolean veya metin değer kabul etmez.")
    return value


def _reject_bool_or_str_for_int(value: Any) -> Any:
    """Tam sayı alanlarına boolean, metin veya kesirli float sızmasını engeller."""
    if isinstance(value, (bool, str, bytes)):
        raise ValueError("Tam sayı alanı boolean veya metin değer kabul etmez.")
    if isinstance(value, float):
        raise ValueError("Tam sayı alanı ondalıklı (float) değer kabul etmez.")
    return value


def _strict_json_bool(value: Any) -> bool:
    """Boolean alanlarına 0/1 veya 'true'/'false' metinlerinin zorla dönüştürülmesini engeller."""
    if type(value).__name__ == "bool_":  # numpy.bool_ uyumluluğu
        return bool(value)
    if not isinstance(value, bool):
        raise ValueError("Alan yalnızca boolean (true/false) değer kabul eder.")
    return value


UtcTimestampStr = Annotated[str, BeforeValidator(_validate_utc_timestamp_str)]
StrictNumber = Annotated[float, BeforeValidator(_reject_bool_or_str_for_float)]
StrictInteger = Annotated[int, BeforeValidator(_reject_bool_or_str_for_int)]
StrictBoolean = Annotated[bool, BeforeValidator(_strict_json_bool)]


class Location(BaseModel):
    """WGS-84 coğrafi konum koordinatları."""

    model_config = ConfigDict(extra="forbid")

    lat: StrictNumber = Field(
        ...,
        ge=-90.0,
        le=90.0,
        allow_inf_nan=False,
        description="Enlem (derece, -90..90).",
    )
    lon: StrictNumber = Field(
        ...,
        ge=-180.0,
        le=180.0,
        allow_inf_nan=False,
        description="Boylam (derece, -180..180).",
    )


class TrafficMetrics(BaseModel):
    """Trafik sensörü ölçümleri (`sensor_type == 'traffic'`)."""

    model_config = ConfigDict(extra="forbid")

    congestion_index: StrictNumber = Field(
        ...,
        ge=0.0,
        le=100.0,
        allow_inf_nan=False,
        description="Trafik yoğunluk indeksi (0..100, % ölçeği).",
    )
    avg_speed_kmh: StrictNumber = Field(
        ...,
        ge=0.0,
        allow_inf_nan=False,
        description="Ortalama araç hızı (km/h, >= 0).",
    )
    vehicle_count: StrictInteger = Field(
        ...,
        ge=0,
        description="Ölçüm aralığındaki araç sayısı (adet, >= 0).",
    )


class AirQualityMetrics(BaseModel):
    """Hava kalitesi sensörü ölçümleri (`sensor_type == 'air_quality'`)."""

    model_config = ConfigDict(extra="forbid")

    pm25_ug_m3: StrictNumber = Field(
        ...,
        ge=0.0,
        allow_inf_nan=False,
        description="PM2.5 partikül madde konsantrasyonu (µg/m³, >= 0).",
    )
    co2_ppm: StrictNumber = Field(
        ...,
        ge=0.0,
        allow_inf_nan=False,
        description="Karbondioksit konsantrasyonu (ppm, >= 0).",
    )
    aqi: StrictInteger = Field(
        ...,
        ge=0,
        le=500,
        description="Hava Kalitesi İndeksi (AQI, 0..500 tam sayı).",
    )


class EnergyMetrics(BaseModel):
    """Enerji şebekesi sensörü ölçümleri (`sensor_type == 'energy'`)."""

    model_config = ConfigDict(extra="forbid")

    load_kw: StrictNumber = Field(
        ...,
        ge=0.0,
        allow_inf_nan=False,
        description="Anlık elektrik yükü (kW, >= 0).",
    )
    voltage_v: StrictNumber = Field(
        ...,
        gt=0.0,
        allow_inf_nan=False,
        description="Hat gerilimi (Volt, > 0).",
    )
    renewable_ratio: StrictNumber = Field(
        ...,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
        description="Yenilenebilir enerji üretim/tüketim oranı (0.0..1.0).",
    )


METRICS_MODEL_BY_SENSOR_TYPE: dict[str, type[BaseModel]] = {
    "traffic": TrafficMetrics,
    "air_quality": AirQualityMetrics,
    "energy": EnergyMetrics,
}


class TelemetryEvent(BaseModel):
    """Ortak CityMind telemetri olay zarfı (v1.0.0)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0.0"] = Field(
        default=SCHEMA_VERSION,
        description="Kontrat semantik sürümü (yalnızca '1.0.0').",
    )
    event_id: str = Field(
        ...,
        pattern=UUID_PATTERN,
        description="Olay tekil kimliği (UUID); ingest idempotency anahtarıdır.",
    )
    sensor_id: str = Field(
        ...,
        min_length=1,
        max_length=128,
        pattern=IDENTIFIER_PATTERN,
        description="Fiziksel veya sanal sensörün benzersiz kimliği.",
    )
    zone_id: str = Field(
        ...,
        min_length=1,
        max_length=64,
        pattern=IDENTIFIER_PATTERN,
        description="Sensörün bulunduğu şehir bölgesi kimliği.",
    )
    sensor_type: SensorType = Field(
        ...,
        description="Sensör alan türü; metrics nesnesinin şemasını belirler.",
    )
    timestamp: UtcTimestampStr = Field(
        ...,
        description="Ölçümün üretildiği zaman damgası (ISO-8601 UTC).",
    )
    location: Location = Field(
        ...,
        description="WGS-84 coğrafi konum koordinatları.",
    )
    metrics: TrafficMetrics | AirQualityMetrics | EnergyMetrics = Field(
        ...,
        description="sensor_type değerine göre doğrulanmış sensör ölçüm nesnesi.",
    )
    is_injected_anomaly: StrictBoolean = Field(
        default=False,
        description="Simülatör tarafından sentetik anomali enjekte edilip edilmediği.",
    )

    @model_validator(mode="before")
    @classmethod
    def _dispatch_metrics_by_sensor_type(cls, data: Any) -> Any:
        """Gelen sözlükteki `metrics` alanını doğrudan ilgili `sensor_type` şemasıyla doğrular."""
        if not isinstance(data, dict):
            return data

        sensor_type = data.get("sensor_type")
        raw_metrics = data.get("metrics")
        target_model = (
            METRICS_MODEL_BY_SENSOR_TYPE.get(sensor_type)
            if isinstance(sensor_type, str)
            else None
        )

        if target_model is not None and isinstance(raw_metrics, dict):
            copied = dict(data)
            copied["metrics"] = target_model.model_validate(raw_metrics)
            return copied

        return data

    @model_validator(mode="after")
    def _verify_sensor_type_metrics_match(self) -> TelemetryEvent:
        """Python nesnesi üzerinden oluşturmalarda da `sensor_type` ve `metrics` uyumunu zorlar."""
        expected_cls = METRICS_MODEL_BY_SENSOR_TYPE[self.sensor_type]
        if not isinstance(self.metrics, expected_cls):
            raise ValueError(
                f"sensor_type='{self.sensor_type}' için metrics tipi "
                f"{expected_cls.__name__} olmalıdır, alınan: {type(self.metrics).__name__}."
            )
        return self


class TelemetryBatchRequest(BaseModel):
    """Toplu telemetri gönderim isteği (1..500 olay)."""

    model_config = ConfigDict(extra="forbid")

    events: list[TelemetryEvent] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Tek seferde gönderilen telemetri olayları dizisi (1..500 öğe).",
    )


class IngestResponse(BaseModel):
    """Telemetri tekil ve toplu veri alım yanıt modeli."""

    model_config = ConfigDict(extra="forbid")

    accepted: StrictInteger = Field(
        ...,
        ge=0,
        description="Bu istekte yeni kabul edilip saklanan olay sayısı.",
    )
    event_ids: list[str] = Field(
        ...,
        description="Bu istekte yeni kabul edilen olayların UUID listesi.",
    )
    total_stored: StrictInteger = Field(
        ...,
        ge=0,
        description="Bellek içi depoda mevcut toplam telemetri kaydı sayısı.",
    )


class AnomalyRecord(BaseModel):
    """ML modülü tarafından üretilen anomali analiz sonucu (`$defs.AnomalyResult`)."""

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
        description="İlgili sensör alan türü.",
    )
    metric_name: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Anomalinin tetiklendiği metrik adı veya 'multivariate'.",
    )
    value: StrictNumber = Field(
        ...,
        allow_inf_nan=False,
        description="Ölçülen metrik değeri.",
    )
    baseline_mean: StrictNumber | None = Field(
        ...,
        allow_inf_nan=False,
        description="Kayan pencere taban çizgisi ortalaması (soğuk başlangıçta null).",
    )
    score: StrictNumber = Field(
        ...,
        allow_inf_nan=False,
        description="Model anomali skoru.",
    )
    is_anomaly: StrictBoolean = Field(
        ...,
        description="Olayın anomali olarak sınıflandırılıp sınıflandırılmadığı.",
    )
    severity: Severity = Field(
        ...,
        description="Anomali önem derecesi.",
    )
    reason: str = Field(
        ...,
        min_length=1,
        max_length=512,
        description="İnsan tarafından okunabilir anomali açıklama metni.",
    )
    detected_at: UtcTimestampStr = Field(
        ...,
        description="Anomali tespitinin yapıldığı zaman damgası (ISO-8601 UTC).",
    )

    @model_validator(mode="after")
    def _verify_anomaly_severity_consistency(self) -> AnomalyRecord:
        """`is_anomaly` bayrağı ile `severity` düzeyi arasındaki kontrat tutarlılığını doğrular."""
        if not self.is_anomaly and self.severity != "none":
            raise ValueError(
                "is_anomaly=False olduğunda severity değeri mutlaka 'none' olmalıdır."
            )
        if self.is_anomaly and self.severity == "none":
            raise ValueError(
                "is_anomaly=True olduğunda severity değeri 'low', 'medium', 'high' "
                "veya 'critical' olmalıdır ('none' olamaz)."
            )
        return self


# Kontrat şemasındaki `$defs.AnomalyResult` adlandırmasıyla uyumluluk takma adı
AnomalyResult = AnomalyRecord


class TelemetryQueryFilters(BaseModel):
    """Son telemetri listeleme sorgusunda uygulanan aktif filtreler."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str | None = None
    sensor_type: SensorType | None = None


class TelemetryListResponse(BaseModel):
    """`GET /api/v1/telemetry/latest` yanıt zarfı (`$defs.TelemetryListResponse`)."""

    model_config = ConfigDict(extra="forbid")

    items: list[TelemetryEvent]
    count: StrictInteger = Field(..., ge=0)
    limit: StrictInteger = Field(..., ge=1, le=1000)
    filters: TelemetryQueryFilters


class AnomalyQueryFilters(BaseModel):
    """Anomali listeleme sorgusunda uygulanan aktif filtreler."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str | None = None
    sensor_type: SensorType | None = None
    severity: Severity | None = None


class AnomalyListResponse(BaseModel):
    """`GET /api/v1/anomalies` yanıt zarfı (`$defs.AnomalyListResponse`)."""

    model_config = ConfigDict(extra="forbid")

    items: list[AnomalyRecord]
    count: StrictInteger = Field(..., ge=0)
    limit: StrictInteger = Field(..., ge=1, le=1000)
    filters: AnomalyQueryFilters


class MapTrafficReading(BaseModel):
    """Bir trafik sensörünün son ölçümü (`$defs.MapTrafficReading`)."""

    model_config = ConfigDict(extra="forbid")

    sensor_id: str
    zone_id: str
    timestamp: UtcTimestampStr
    location: Location
    metrics: TrafficMetrics


class MapTrafficResponse(BaseModel):
    """`GET /api/v1/map/traffic` yanıtı."""

    model_config = ConfigDict(extra="forbid")

    latest_timestamp: UtcTimestampStr | None
    sensor_count: StrictInteger = Field(..., ge=0)
    vehicle_count: StrictInteger = Field(..., ge=0)
    avg_speed_kmh: StrictNumber | None
    avg_congestion_index: StrictNumber | None
    items: list[MapTrafficReading]


class MapAlert(BaseModel):
    """Konumu eklenmiş anomali kaydı (`$defs.MapAlert`)."""

    model_config = ConfigDict(extra="forbid")

    anomaly: AnomalyRecord
    location: Location


class MapAlertsResponse(BaseModel):
    """`GET /api/v1/map/alerts` yanıtı."""

    model_config = ConfigDict(extra="forbid")

    items: list[MapAlert]
    count: StrictInteger = Field(..., ge=0)


class ZoneSummary(BaseModel):
    """Bölge bazlı toplulaştırılmış durum özeti (`$defs.ZoneSummary`)."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(..., min_length=1)
    sensor_count: StrictInteger = Field(..., ge=0)
    event_count: StrictInteger = Field(..., ge=0)
    anomaly_count: StrictInteger = Field(..., ge=0)
    max_severity: Severity
    latest_timestamp: UtcTimestampStr | None = None


class AnomaliesBySeverity(BaseModel):
    """Önem derecesine göre anomali kayıt dağılımı."""

    model_config = ConfigDict(extra="forbid")

    none: StrictInteger = Field(default=0, ge=0)
    low: StrictInteger = Field(default=0, ge=0)
    medium: StrictInteger = Field(default=0, ge=0)
    high: StrictInteger = Field(default=0, ge=0)
    critical: StrictInteger = Field(default=0, ge=0)


class TrafficTypeStats(BaseModel):
    """Trafik sensör tipi özet istatistikleri."""

    model_config = ConfigDict(extra="forbid")

    event_count: StrictInteger = Field(default=0, ge=0)
    sensor_count: StrictInteger = Field(default=0, ge=0)
    avg_congestion_index: StrictNumber | None = Field(default=None, allow_inf_nan=False)
    avg_speed_kmh: StrictNumber | None = Field(default=None, allow_inf_nan=False)


class AirQualityTypeStats(BaseModel):
    """Hava kalitesi sensör tipi özet istatistikleri."""

    model_config = ConfigDict(extra="forbid")

    event_count: StrictInteger = Field(default=0, ge=0)
    sensor_count: StrictInteger = Field(default=0, ge=0)
    avg_pm25_ug_m3: StrictNumber | None = Field(default=None, allow_inf_nan=False)
    avg_aqi: StrictNumber | None = Field(default=None, allow_inf_nan=False)


class EnergyTypeStats(BaseModel):
    """Enerji sensör tipi özet istatistikleri."""

    model_config = ConfigDict(extra="forbid")

    event_count: StrictInteger = Field(default=0, ge=0)
    sensor_count: StrictInteger = Field(default=0, ge=0)
    avg_load_kw: StrictNumber | None = Field(default=None, allow_inf_nan=False)
    avg_renewable_ratio: StrictNumber | None = Field(default=None, allow_inf_nan=False)


class SensorTypeStats(BaseModel):
    """Tüm sensör tipleri için toplulaştırılmış metrik istatistikleri."""

    model_config = ConfigDict(extra="forbid")

    traffic: TrafficTypeStats
    air_quality: AirQualityTypeStats
    energy: EnergyTypeStats


class DashboardSummaryResponse(BaseModel):
    """`GET /api/v1/dashboard/summary` yanıt modeli (`$defs.DashboardSummaryResponse`)."""

    model_config = ConfigDict(extra="forbid")

    generated_at: UtcTimestampStr
    total_events: StrictInteger = Field(..., ge=0)
    active_sensors: StrictInteger = Field(..., ge=0)
    total_anomalies: StrictInteger = Field(..., ge=0)
    anomalies_by_severity: AnomaliesBySeverity
    sensor_type_stats: SensorTypeStats
    zones: list[ZoneSummary]
    recent_anomalies: list[AnomalyRecord]


class HealthResponse(BaseModel):
    """`GET /health` servis sağlık ve hazırlık yanıt modeli (`$defs.HealthResponse`)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ok", "degraded"] = "ok"
    service: str = Field(default="citymind-backend", min_length=1)
    version: str = Field(default=SCHEMA_VERSION, min_length=1)
    timestamp: UtcTimestampStr
    telemetry_count: StrictInteger = Field(default=0, ge=0)
    anomaly_count: StrictInteger = Field(default=0, ge=0)


class ErrorDetail(BaseModel):
    """Yapılandırılmış hata ayrıntı nesnesi (ham stack trace içermez)."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    details: list[Any] | dict[str, Any] | None = None
    timestamp: UtcTimestampStr
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Standart API hata yanıt zarfı (`$defs.ErrorResponse`)."""

    model_config = ConfigDict(extra="forbid")

    error: ErrorDetail
