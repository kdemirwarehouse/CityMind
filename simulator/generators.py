"""CityMind deterministik sentetik telemetri üreteçleri.

Trafik, hava kalitesi ve enerji sensörleri için günlük döngüsel (diurnal) taban
örüntülerine sahip, seed'li PRNG ile %100 tekrarlanabilir ve kontrollü anomali
enjeksiyonu destekleyen olay üreteçlerini içerir.
"""

from __future__ import annotations

import math
import random
import time
import uuid
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from simulator.config import (
    SCHEMA_VERSION,
    SENSOR_PROFILES,
    SensorProfile,
    SimulationConfig,
    ZoneConfig,
)

_UNSET: Any = object()


def _clamp(value: float, low: float, high: float) -> float:
    """Sayısal değeri [low, high] aralığına sınırlar."""
    return max(low, min(high, value))


def _derive_tick_seed(base_seed: int, tick_index: int) -> int:
    """Taban seed ve tick indeksinden süreçler arası deterministik 64-bit tohum türetir."""
    mask = 0xFFFFFFFFFFFFFFFF
    z = ((base_seed & mask) ^ (((tick_index & mask) + 1) * 0x9E3779B97F4A7C15)) & mask
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
    return (z ^ (z >> 31)) & mask


def _deterministic_uuid4(rng: random.Random) -> str:
    """Seed'li PRNG kullanarak RFC 4122 uyumlu deterministik UUID v4 üretir."""
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def parse_utc_datetime(ts: datetime | str) -> datetime:
    """ISO-8601 dizesini veya datetime nesnesini UTC timezone-aware datetime'a dönüştürür."""
    if isinstance(ts, str):
        normalized = ts.strip()
        if normalized.endswith("Z"):
            normalized = normalized[:-1] + "+00:00"
        dt = datetime.fromisoformat(normalized)
    elif isinstance(ts, datetime):
        dt = ts
    else:
        raise TypeError(f"Desteklenmeyen zaman damgası tipi: {type(ts)!r}")

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_utc_timestamp(ts: datetime | str | None = None) -> str:
    """Zaman damgasını kontrat uyumlu ISO-8601 UTC ('...Z') biçimine serileştirir."""
    dt = datetime.now(timezone.utc) if ts is None else parse_utc_datetime(ts)
    if dt.microsecond:
        return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _compute_diurnal_factors(hour: float) -> tuple[float, float, float]:
    """Günün saatine (0..24) göre trafik zirve, enerji yük ve güneş üretim çarpanlarını hesaplar."""
    h = hour % 24.0

    # Sabah (08:30) ve akşam (18:30) zirve saatleri + gündüz taban hareketliliği
    morning_peak = math.exp(-0.5 * ((h - 8.5) / 1.75) ** 2)
    evening_peak = math.exp(-0.5 * ((h - 18.5) / 2.0) ** 2)
    daytime_wave = 0.30 * max(0.0, math.sin(math.pi * (h - 6.0) / 16.0)) if 6.0 <= h <= 22.0 else 0.0
    rush_factor = _clamp(max(morning_peak, evening_peak) * 0.85 + daytime_wave, 0.0, 1.0)

    # Ticari gündüz yükü + akşam konut tepe talebi (19:30)
    business_wave = 0.55 * max(0.0, math.sin(math.pi * (h - 6.5) / 14.5)) if 6.5 <= h <= 21.0 else 0.0
    evening_load_peak = 0.65 * math.exp(-0.5 * ((h - 19.5) / 2.2) ** 2)
    energy_load_factor = _clamp(business_wave + evening_load_peak, 0.0, 1.0)

    # Güneş ışınımı döngüsü (06:30 - 18:30 arası)
    solar_factor = (
        _clamp(math.sin(math.pi * (h - 6.5) / 12.0), 0.0, 1.0)
        if 6.5 <= h <= 18.5
        else 0.0
    )

    return rush_factor, energy_load_factor, solar_factor


def generate_traffic_metrics(
    rng: random.Random,
    zone: ZoneConfig,
    profile: SensorProfile,
    hour: float,
    *,
    inject_anomaly: bool = False,
    anomaly_mode: str = "spike",
    anomaly_multiplier: float = 2.5,
) -> dict[str, float | int]:
    """Kontrat uyumlu trafik sensörü metriklerini üretir."""
    p = profile.params
    rush_factor, _, _ = _compute_diurnal_factors(hour)

    congestion = (
        p["base_congestion"] + p["rush_congestion_gain"] * rush_factor
    ) * zone.activity_factor + rng.gauss(0.0, p["congestion_noise_std"])
    congestion = _clamp(congestion, 3.0, 82.0)

    avg_speed = (
        p["free_flow_speed_kmh"]
        - p["congestion_speed_slope"] * congestion
        + rng.gauss(0.0, p["speed_noise_std"])
    )
    avg_speed = _clamp(avg_speed, p["min_normal_speed_kmh"], p["max_speed_kmh"])

    vehicles = (
        p["base_vehicle_count"] + p["rush_vehicle_gain"] * rush_factor
    ) * zone.activity_factor + rng.gauss(0.0, p["vehicle_noise_std"])
    vehicles = max(5.0, vehicles)

    if inject_anomaly:
        mult = anomaly_multiplier if anomaly_multiplier >= 1.0 else (1.0 / anomaly_multiplier)
        effective_mode = "drop" if anomaly_multiplier < 1.0 else anomaly_mode
        if effective_mode == "spike":
            # Ani trafik kilitlenmesi: yoğunluk ve araç sayısı sıçrar, hız çakılır
            congestion = _clamp(max(p["spike_min_congestion"], congestion * mult), 0.0, 100.0)
            avg_speed = _clamp(avg_speed / (mult * 1.6), 1.5, p["max_speed_kmh"])
            vehicles = vehicles * mult * 1.35
        else:
            # Ani akış kesintisi / düşüş anomalisi
            congestion = _clamp(congestion / (mult * 2.4), 0.0, 100.0)
            avg_speed = _clamp(avg_speed * min(mult, 2.2), 0.0, p["max_speed_kmh"])
            vehicles = max(0.0, vehicles / (mult * 3.5))

    return {
        "congestion_index": round(float(_clamp(congestion, 0.0, 100.0)), 2),
        "avg_speed_kmh": round(float(max(0.0, avg_speed)), 2),
        "vehicle_count": int(max(0, round(vehicles))),
    }


def generate_air_quality_metrics(
    rng: random.Random,
    zone: ZoneConfig,
    profile: SensorProfile,
    hour: float,
    *,
    inject_anomaly: bool = False,
    anomaly_mode: str = "spike",
    anomaly_multiplier: float = 2.5,
) -> dict[str, float | int]:
    """Kontrat uyumlu hava kalitesi sensörü metriklerini üretir."""
    p = profile.params
    # Hava kirliliği trafik zirvesini hafif gecikmeli takip eder
    rush_factor, _, _ = _compute_diurnal_factors((hour - 0.75) % 24.0)

    pm25 = (
        p["base_pm25"] + p["rush_pm25_gain"] * rush_factor
    ) * zone.activity_factor + rng.gauss(0.0, p["pm25_noise_std"])
    pm25 = max(2.0, pm25)

    co2 = (
        p["base_co2"]
        + (p["rush_co2_gain"] * rush_factor) * zone.activity_factor
        + rng.gauss(0.0, p["co2_noise_std"])
    )
    co2 = max(380.0, co2)

    aqi_float = (
        pm25 * p["aqi_pm25_weight"]
        + max(0.0, co2 - p["aqi_co2_baseline"]) * p["aqi_co2_weight"]
    )

    if inject_anomaly:
        mult = anomaly_multiplier if anomaly_multiplier >= 1.0 else (1.0 / anomaly_multiplier)
        effective_mode = "drop" if anomaly_multiplier < 1.0 else anomaly_mode
        if effective_mode == "spike":
            # Ani emisyon / duman sıçraması
            pm25 = pm25 * mult * 1.65
            co2 = co2 + p["spike_co2_step"] * mult
            aqi_float = max(p["spike_min_aqi"], aqi_float * mult * 1.55)
        else:
            # Sensör kalibrasyon çökmesi / anormal düşük okuma
            pm25 = max(0.2, pm25 / (mult * 3.2))
            co2 = max(p["drop_min_co2"], co2 / max(1.6, mult * 0.9))
            aqi_float = max(1.0, aqi_float / (mult * 3.0))

    return {
        "pm25_ug_m3": round(float(max(0.0, pm25)), 2),
        "co2_ppm": round(float(max(0.0, co2)), 2),
        "aqi": int(_clamp(round(aqi_float), 0, 500)),
    }


def generate_energy_metrics(
    rng: random.Random,
    zone: ZoneConfig,
    profile: SensorProfile,
    hour: float,
    *,
    inject_anomaly: bool = False,
    anomaly_mode: str = "spike",
    anomaly_multiplier: float = 2.5,
) -> dict[str, float]:
    """Kontrat uyumlu enerji şebekesi sensörü metriklerini üretir."""
    p = profile.params
    _, load_factor, solar_factor = _compute_diurnal_factors(hour)

    load_kw = (
        p["base_load_kw"] + p["peak_load_gain_kw"] * load_factor
    ) * zone.activity_factor + rng.gauss(0.0, p["load_noise_std"])
    load_kw = max(80.0, load_kw)

    voltage_v = (
        p["nominal_voltage_v"]
        - p["load_voltage_sag_v"] * load_factor
        + rng.gauss(0.0, p["voltage_noise_std"])
    )

    renewable_ratio = (
        p["base_renewable_ratio"]
        + p["solar_renewable_gain"] * solar_factor
        + rng.gauss(0.0, p["renewable_noise_std"])
    )
    renewable_ratio = _clamp(renewable_ratio, 0.04, 0.88)

    if inject_anomaly:
        mult = anomaly_multiplier if anomaly_multiplier >= 1.0 else (1.0 / anomaly_multiplier)
        effective_mode = "drop" if anomaly_multiplier < 1.0 else anomaly_mode
        if effective_mode == "spike":
            # Aşırı şebeke yükü ve gerilim darbesi
            load_kw = load_kw * mult * 1.4
            voltage_v = voltage_v + p["spike_voltage_step_v"] * mult
            renewable_ratio = _clamp(renewable_ratio / (mult * 1.5), 0.0, 1.0)
        else:
            # Trafo açması / gerilim düşümü (brownout) - voltage_v kesin pozitif (> 0) kalır
            load_kw = max(12.0, load_kw / (mult * 2.8))
            voltage_v = max(p["min_safe_voltage_v"], voltage_v - p["drop_voltage_step_v"] * mult)
            renewable_ratio = _clamp(renewable_ratio, 0.0, 1.0)

    return {
        "load_kw": round(float(max(0.0, load_kw)), 2),
        "voltage_v": round(float(max(1.0, voltage_v)), 2),
        "renewable_ratio": round(float(_clamp(renewable_ratio, 0.0, 1.0)), 4),
    }


class TelemetrySimulator:
    """Yapılandırılabilir, deterministik sanal şehir telemetri simülatörü."""

    def __init__(self, config: SimulationConfig | None = None) -> None:
        self.config = config or SimulationConfig()

    def _create_tick_rng(self, tick_index: int) -> random.Random:
        """Verilen tick için seed'li (veya seed=None ise sistem tabanlı) PRNG oluşturur."""
        if self.config.seed is None:
            return random.Random()
        return random.Random(_derive_tick_seed(self.config.seed, tick_index))

    def _resolve_timestamp_and_hour(
        self,
        tick_index: int,
        timestamp: datetime | str | None = None,
        run_reference_utc: datetime | None = None,
    ) -> tuple[str, float]:
        """Olay zarfı UTC zaman damgasını ve günlük döngü saatini çözümler."""
        if timestamp is not None:
            dt = parse_utc_datetime(timestamp)
            hour = dt.hour + (dt.minute / 60.0) + (dt.second / 3600.0)
            return format_utc_timestamp(dt), hour

        if self.config.start_timestamp is not None:
            base_dt = parse_utc_datetime(self.config.start_timestamp)
            step_seconds = (
                self.config.interval
                if self.config.interval > 0.0
                else self.config.virtual_step_minutes * 60.0
            )
            dt = base_dt + timedelta(seconds=tick_index * step_seconds)
            hour = dt.hour + (dt.minute / 60.0) + (dt.second / 3600.0)
            return format_utc_timestamp(dt), hour

        # Canlı çalışma zamanında zarf zaman damgası gerçek UTC zamanını kullanırken,
        # metriklerin günlük döngüsü aynı seed ile tekrarlanabilirlik için sanal saati izler.
        if run_reference_utc is not None and self.config.interval == 0.0:
            dt = run_reference_utc + timedelta(seconds=tick_index)
        else:
            dt = datetime.now(timezone.utc)

        virtual_hour = (
            self.config.virtual_initial_hour
            + (tick_index * self.config.virtual_step_minutes) / 60.0
        ) % 24.0
        return format_utc_timestamp(dt), virtual_hour

    def generate_tick(
        self,
        tick_index: int = 0,
        timestamp: datetime | str | None = None,
        *,
        _run_reference_utc: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Tek bir simülasyon adımı (tick) için tüm bölge ve sensör olaylarını üretir."""
        if tick_index < 0:
            raise ValueError("tick_index negatif olamaz.")

        rng = self._create_tick_rng(tick_index)
        iso_timestamp, diurnal_hour = self._resolve_timestamp_and_hour(
            tick_index=tick_index,
            timestamp=timestamp,
            run_reference_utc=_run_reference_utc,
        )

        events: list[dict[str, Any]] = []
        for zone in self.config.zones:
            for sensor_type in self.config.sensor_types:
                profile = SENSOR_PROFILES[sensor_type]
                event_id = _deterministic_uuid4(rng)
                anomaly_roll = rng.random()
                anomaly_mode = "spike" if rng.random() < 0.65 else "drop"

                is_anomaly = bool(
                    self.config.enable_anomalies
                    and self.config.anomaly_rate > 0.0
                    and anomaly_roll < self.config.anomaly_rate
                )

                if sensor_type == "traffic":
                    metrics = generate_traffic_metrics(
                        rng,
                        zone,
                        profile,
                        diurnal_hour,
                        inject_anomaly=is_anomaly,
                        anomaly_mode=anomaly_mode,
                        anomaly_multiplier=self.config.anomaly_multiplier,
                    )
                elif sensor_type == "air_quality":
                    metrics = generate_air_quality_metrics(
                        rng,
                        zone,
                        profile,
                        diurnal_hour,
                        inject_anomaly=is_anomaly,
                        anomaly_mode=anomaly_mode,
                        anomaly_multiplier=self.config.anomaly_multiplier,
                    )
                elif sensor_type == "energy":
                    metrics = generate_energy_metrics(
                        rng,
                        zone,
                        profile,
                        diurnal_hour,
                        inject_anomaly=is_anomaly,
                        anomaly_mode=anomaly_mode,
                        anomaly_multiplier=self.config.anomaly_multiplier,
                    )
                else:
                    raise ValueError(f"Bilinmeyen sensor_type: {sensor_type}")

                sensor_id = f"{profile.id_prefix}-{zone.slug}-01"
                location = {
                    "lat": round(_clamp(zone.lat + profile.lat_offset, -90.0, 90.0), 6),
                    "lon": round(_clamp(zone.lon + profile.lon_offset, -180.0, 180.0), 6),
                }

                events.append(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "event_id": event_id,
                        "sensor_id": sensor_id,
                        "zone_id": zone.zone_id,
                        "sensor_type": sensor_type,
                        "timestamp": iso_timestamp,
                        "location": location,
                        "metrics": metrics,
                        "is_injected_anomaly": is_anomaly,
                    }
                )

        return events

    def iter_ticks(
        self,
        ticks: int | None = None,
        *,
        start_timestamp: datetime | str | None = None,
        sleep: bool = False,
    ) -> Iterator[list[dict[str, Any]]]:
        """Belirtilen adım sayısı kadar (None veya <= 0 ise süresiz) tick olay listesi üretir."""
        effective_sim = (
            TelemetrySimulator(replace(self.config, start_timestamp=start_timestamp))
            if start_timestamp is not None
            else self
        )
        run_ref = datetime.now(timezone.utc)
        tick_index = 0

        while ticks is None or ticks <= 0 or tick_index < ticks:
            if sleep and tick_index > 0 and effective_sim.config.interval > 0.0:
                time.sleep(effective_sim.config.interval)
            yield effective_sim.generate_tick(
                tick_index=tick_index,
                _run_reference_utc=run_ref,
            )
            tick_index += 1

    def iter_events(
        self,
        ticks: int | None = None,
        *,
        start_timestamp: datetime | str | None = None,
        sleep: bool = False,
    ) -> Iterator[dict[str, Any]]:
        """Tick olaylarını düzleştirilmiş tekil olay akışı (stream) olarak üretir."""
        for tick_events in self.iter_ticks(
            ticks=ticks,
            start_timestamp=start_timestamp,
            sleep=sleep,
        ):
            yield from tick_events


# Geriye dönük / alternatif isimlendirme uyumluluğu
TelemetryGenerator = TelemetrySimulator


def _build_effective_config(
    config: SimulationConfig | None = None,
    *,
    seed: int | None | object = _UNSET,
    interval: float | object = _UNSET,
    anomaly_rate: float | object = _UNSET,
    anomaly_multiplier: float | object = _UNSET,
    enable_anomalies: bool | object = _UNSET,
    start_timestamp: datetime | str | None | object = _UNSET,
) -> SimulationConfig:
    """Mevcut SimulationConfig üzerine isteğe bağlı parametre geçersiz kılmalarını uygular."""
    cfg = config or SimulationConfig()
    overrides: dict[str, Any] = {}
    if seed is not _UNSET:
        overrides["seed"] = seed
    if interval is not _UNSET:
        overrides["interval"] = interval
    if anomaly_rate is not _UNSET:
        overrides["anomaly_rate"] = anomaly_rate
    if anomaly_multiplier is not _UNSET:
        overrides["anomaly_multiplier"] = anomaly_multiplier
    if enable_anomalies is not _UNSET:
        overrides["enable_anomalies"] = enable_anomalies
    if start_timestamp is not _UNSET:
        overrides["start_timestamp"] = start_timestamp
    return replace(cfg, **overrides) if overrides else cfg


def generate_tick(
    tick_index: int = 0,
    timestamp: datetime | str | None = None,
    config: SimulationConfig | None = None,
    *,
    seed: int | None | object = _UNSET,
    anomaly_rate: float | object = _UNSET,
    anomaly_multiplier: float | object = _UNSET,
    enable_anomalies: bool | object = _UNSET,
) -> list[dict[str, Any]]:
    """Doğrudan çağrılabilir tek adımlık (tick) telemetri üretim fonksiyonu."""
    effective_cfg = _build_effective_config(
        config,
        seed=seed,
        anomaly_rate=anomaly_rate,
        anomaly_multiplier=anomaly_multiplier,
        enable_anomalies=enable_anomalies,
    )
    return TelemetrySimulator(effective_cfg).generate_tick(
        tick_index=tick_index,
        timestamp=timestamp,
    )


def iter_ticks(
    ticks: int | SimulationConfig | None = None,
    config: SimulationConfig | None = None,
    *,
    start_timestamp: datetime | str | None = None,
    seed: int | None | object = _UNSET,
    interval: float | object = _UNSET,
    anomaly_rate: float | object = _UNSET,
    anomaly_multiplier: float | object = _UNSET,
    enable_anomalies: bool | object = _UNSET,
    sleep: bool = False,
) -> Iterator[list[dict[str, Any]]]:
    """Doğrudan çağrılabilir çok adımlı (tick bazlı) telemetri üreteç fonksiyonu."""
    if isinstance(ticks, SimulationConfig):
        config = ticks
        resolved_ticks: int | None = None
    else:
        resolved_ticks = ticks

    effective_cfg = _build_effective_config(
        config,
        seed=seed,
        interval=interval,
        anomaly_rate=anomaly_rate,
        anomaly_multiplier=anomaly_multiplier,
        enable_anomalies=enable_anomalies,
    )
    yield from TelemetrySimulator(effective_cfg).iter_ticks(
        ticks=resolved_ticks,
        start_timestamp=start_timestamp,
        sleep=sleep,
    )
