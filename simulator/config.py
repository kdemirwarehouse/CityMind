"""CityMind sanal şehir sensör simülatörü yapılandırma tanımları.

Şehir bölgeleri, sensör profilleri ve simülasyon çalışma parametrelerini
sabit sihirli değerlerden arındırılmış biçimde merkezileştirir.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from types import MappingProxyType
from typing import Final, Mapping

SCHEMA_VERSION: Final[str] = "1.0.0"
SENSOR_TYPES: Final[tuple[str, ...]] = ("traffic", "air_quality", "energy")


@dataclass(frozen=True)
class ZoneConfig:
    """Sanal şehir bölgesi topoloji ve yoğunluk tanımı."""

    zone_id: str
    name: str
    lat: float
    lon: float
    activity_factor: float = 1.0

    def __post_init__(self) -> None:
        if not self.zone_id:
            raise ValueError("zone_id boş olamaz.")
        if not (-90.0 <= self.lat <= 90.0):
            raise ValueError(f"Geçersiz enlem (lat): {self.lat}")
        if not (-180.0 <= self.lon <= 180.0):
            raise ValueError(f"Geçersiz boylam (lon): {self.lon}")
        if self.activity_factor <= 0.0:
            raise ValueError("activity_factor pozitif olmalıdır.")

    @property
    def slug(self) -> str:
        """Sensör kimliği üretiminde kullanılan kısa bölge tanımlayıcısı."""
        return self.zone_id.removeprefix("zone-")


@dataclass(frozen=True)
class SensorProfile:
    """Sensör alan türü için konum ofseti ve taban istatistik parametreleri."""

    sensor_type: str
    id_prefix: str
    lat_offset: float
    lon_offset: float
    params: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sensor_type not in SENSOR_TYPES:
            raise ValueError(f"Desteklenmeyen sensor_type: {self.sensor_type}")
        object.__setattr__(self, "params", MappingProxyType(dict(self.params)))


# Kontrat örnekleriyle uyumlu varsayılan şehir bölgeleri
DEFAULT_ZONES: Final[tuple[ZoneConfig, ...]] = (
    ZoneConfig(
        zone_id="zone-rektorluk",
        name="Fırat Rektörlük",
        lat=38.6783,
        lon=39.2029,
        activity_factor=1.08,
    ),
    ZoneConfig(
        zone_id="zone-muhendislik",
        name="Fırat Mühendislik",
        lat=38.6763,
        lon=39.1918,
        activity_factor=1.12,
    ),
    ZoneConfig(
        zone_id="zone-hastane",
        name="Fırat Hastanesi Girişi",
        lat=38.6786,
        lon=39.2072,
        activity_factor=1.15,
    ),
    ZoneConfig(
        zone_id="zone-teknoloji",
        name="Fırat Teknoloji Fakültesi",
        lat=38.6804,
        lon=39.1972,
        activity_factor=0.92,
    ),
)

ZONES: Final[tuple[ZoneConfig, ...]] = DEFAULT_ZONES
ZONE_BY_ID: Final[Mapping[str, ZoneConfig]] = MappingProxyType(
    {zone.zone_id: zone for zone in DEFAULT_ZONES}
)

# Her sensör tipi için günlük döngü, gürültü ve fiziksel sınır parametreleri
SENSOR_PROFILES: Final[Mapping[str, SensorProfile]] = MappingProxyType(
    {
        "traffic": SensorProfile(
            sensor_type="traffic",
            id_prefix="traffic",
            lat_offset=0.0004,
            lon_offset=-0.0003,
            params={
                "base_congestion": 22.0,
                "rush_congestion_gain": 42.0,
                "congestion_noise_std": 2.4,
                "free_flow_speed_kmh": 82.0,
                "congestion_speed_slope": 0.62,
                "speed_noise_std": 2.0,
                "min_normal_speed_kmh": 12.0,
                "max_speed_kmh": 150.0,
                "base_vehicle_count": 45.0,
                "rush_vehicle_gain": 135.0,
                "vehicle_noise_std": 7.5,
                "spike_min_congestion": 92.0,
            },
        ),
        "air_quality": SensorProfile(
            sensor_type="air_quality",
            id_prefix="air",
            lat_offset=-0.0003,
            lon_offset=0.0005,
            params={
                "base_pm25": 15.5,
                "rush_pm25_gain": 18.5,
                "pm25_noise_std": 1.6,
                "base_co2": 406.0,
                "rush_co2_gain": 54.0,
                "co2_noise_std": 4.5,
                "aqi_pm25_weight": 2.35,
                "aqi_co2_baseline": 400.0,
                "aqi_co2_weight": 0.25,
                "spike_co2_step": 175.0,
                "spike_min_aqi": 215.0,
                "drop_min_co2": 185.0,
            },
        ),
        "energy": SensorProfile(
            sensor_type="energy",
            id_prefix="energy",
            lat_offset=0.0002,
            lon_offset=0.0002,
            params={
                "base_load_kw": 760.0,
                "peak_load_gain_kw": 540.0,
                "load_noise_std": 22.0,
                "nominal_voltage_v": 230.0,
                "load_voltage_sag_v": 2.6,
                "voltage_noise_std": 0.75,
                "min_safe_voltage_v": 90.0,
                "spike_voltage_step_v": 18.0,
                "drop_voltage_step_v": 30.0,
                "base_renewable_ratio": 0.14,
                "solar_renewable_gain": 0.44,
                "renewable_noise_std": 0.018,
            },
        ),
    }
)


@dataclass
class SimulationConfig:
    """Simülatör çalışma zamanı ve anomali enjeksiyon yapılandırması."""

    interval: float = 1.0
    seed: int | None = 42
    anomaly_rate: float = 0.05
    anomaly_multiplier: float = 2.5
    endpoint: str | None = None
    enable_anomalies: bool = True
    zones: tuple[ZoneConfig, ...] = DEFAULT_ZONES
    sensor_types: tuple[str, ...] = SENSOR_TYPES
    start_timestamp: datetime | str | None = None
    virtual_initial_hour: float = 9.0
    virtual_step_minutes: float = 15.0
    http_timeout: float = 5.0
    max_retries: int = 3
    retry_backoff_base: float = 0.25
    batch_max_size: int = 500

    def __post_init__(self) -> None:
        if self.interval < 0.0:
            raise ValueError("interval negatif olamaz.")
        if not (0.0 <= self.anomaly_rate <= 1.0):
            raise ValueError("anomaly_rate [0.0, 1.0] aralığında olmalıdır.")
        if self.anomaly_multiplier <= 0.0:
            raise ValueError("anomaly_multiplier pozitif (> 0.0) olmalıdır.")
        if not self.zones:
            raise ValueError("En az bir şehir bölgesi (zones) tanımlanmalıdır.")
        if not self.sensor_types:
            raise ValueError("En az bir sensör tipi (sensor_types) tanımlanmalıdır.")
        invalid_types = [s for s in self.sensor_types if s not in SENSOR_TYPES]
        if invalid_types:
            raise ValueError(f"Geçersiz sensör tipleri: {invalid_types}")
        if not (1 <= self.batch_max_size <= 500):
            raise ValueError("batch_max_size kontrat gereği 1..500 aralığında olmalıdır.")
        self.zones = tuple(self.zones)
        self.sensor_types = tuple(self.sensor_types)
