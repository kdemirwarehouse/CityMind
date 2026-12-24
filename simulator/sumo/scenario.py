"""SUMO trafik senaryosunu doğrular ve kalkış takvimini belirler."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .adapter import SumoRunConfig

DEFAULT_SCENARIO = Path(__file__).with_name("firat-traffic.json")
# Sentetik profillerde art arda iki kalkış arasındaki saniye sayısı.
PROFILE_INTERVALS = {"normal": 6, "morning": 2, "evening": 3, "low": 12}


@dataclass(frozen=True)
class Demand:
    profile: str
    count: int
    interval_seconds: int
    pattern: str = "local"
    min_trip_m: int = 1500


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    zone_id: str
    network: Path
    run: SumoRunConfig
    sample_seconds: int
    demand: Demand


def _load_demand(data: object, duration_seconds: int) -> Demand:
    allowed = {"profile", "count", "interval_seconds", "pattern", "min_trip_m"}
    if not isinstance(data, dict) or data.keys() - allowed:
        raise ValueError(f"demand yalnızca {', '.join(sorted(allowed))} içerebilir.")
    profile = data.get("profile")
    if not isinstance(profile, str) or profile not in PROFILE_INTERVALS:
        raise ValueError("demand.profile normal, morning, evening veya low olmalı.")
    interval = data.get("interval_seconds", PROFILE_INTERVALS[profile])
    if type(interval) is not int or interval <= 0:
        raise ValueError("demand.interval_seconds pozitif tam saniye olmalı.")

    # İlk kalkış 0'da, son kalkış koşu bitmeden yapılır.
    capacity = 1 + (duration_seconds - 1) // interval
    count = data.get("count", capacity)
    if type(count) is not int or not 1 <= count <= capacity:
        raise ValueError(f"Bu süre ve kalkış aralığında demand.count 1..{capacity} arasında tamsayı olmalı.")
    pattern = data.get("pattern", "local")
    if pattern not in ("local", "arterial"):
        raise ValueError("demand.pattern local veya arterial olmalı.")
    min_trip = data.get("min_trip_m", 1500)
    if type(min_trip) is not int or min_trip <= 0:
        raise ValueError("demand.min_trip_m pozitif tam metre olmalı.")
    return Demand(profile, count, interval, pattern, min_trip)


def load_scenario(path: Path = DEFAULT_SCENARIO) -> Scenario:
    """Göreli ağ yolu, komutun çalıştırıldığı dizine göre yorumlanır."""
    data = json.loads(path.read_text(encoding="utf-8"))
    fields = {"scenario_id", "zone_id", "network", "run", "sample_seconds", "demand"}
    if not isinstance(data, dict) or data.keys() != fields:
        raise ValueError("Senaryoda scenario_id, zone_id, network, run, sample_seconds ve demand olmalı.")
    for field in ("scenario_id", "zone_id", "network"):
        if not isinstance(data[field], str) or not data[field].strip():
            raise ValueError(f"{field} boş olmayan metin olmalı.")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", data["zone_id"]):
        raise ValueError("zone_id telemetri v1 biçimine uymalı.")
    try:
        run = SumoRunConfig(**data["run"])
    except TypeError as exc:
        raise ValueError("Geçersiz run alanları.") from exc
    sample = data["sample_seconds"]
    if type(sample) is not int or not 0 < sample <= run.duration_seconds or sample % run.step_seconds:
        raise ValueError("sample_seconds adımın pozitif tam katı olmalı ve süreyi aşmamalı.")
    return Scenario(
        scenario_id=data["scenario_id"],
        zone_id=data["zone_id"],
        network=Path(data["network"]),
        run=run,
        sample_seconds=sample,
        demand=_load_demand(data["demand"], run.duration_seconds),
    )
