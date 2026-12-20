"""SUMO adaptör sözleşmesi v1 ve doğrulanmış pilot ayarları."""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

DEFAULT_CONFIG = Path(__file__).with_name("pilot.json")
BoundingBox = tuple[float, float, float, float]


@dataclass(frozen=True)
class SumoRunConfig:
    seed: int
    start_utc: str
    step_seconds: int
    duration_seconds: int

    def __post_init__(self) -> None:
        if type(self.seed) is not int or not 0 <= self.seed <= 2**31 - 1:
            raise ValueError("seed, 0 ile 2147483647 arasında tamsayı olmalı.")
        if not isinstance(self.start_utc, str) or "T" not in self.start_utc:
            raise ValueError("start_utc ISO 8601 UTC zaman damgası olmalı.")
        if datetime.fromisoformat(self.start_utc).utcoffset() != timedelta(0):
            raise ValueError("start_utc UTC olmalı (Z veya +00:00).")
        if any(type(n) is not int or n <= 0 for n in (self.step_seconds, self.duration_seconds)):
            raise ValueError("Adım ve süre pozitif tam saniye olmalı.")
        if self.duration_seconds % self.step_seconds:
            raise ValueError("Süre, adımın tam katı olmalı.")


def load_config(path: Path = DEFAULT_CONFIG) -> tuple[BoundingBox, SumoRunConfig]:
    """WGS84 batı, güney, doğu, kuzey sınırlarını ve koşu ayarlarını okur."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.keys() != {"bbox", "run"}:
        raise ValueError("Pilot ayarları bbox ve run alanlarından oluşmalı.")
    bbox = data["bbox"]
    if not isinstance(bbox, list) or len(bbox) != 4 or any(type(n) not in (int, float) for n in bbox):
        raise ValueError("bbox dört sayı içermeli.")
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Geçersiz WGS84 sınırları veya koordinat sırası.")
    try:
        run = SumoRunConfig(**data["run"])
    except TypeError as exc:
        raise ValueError("Geçersiz run alanları.") from exc
    return (west, south, east, north), run


@dataclass(frozen=True)
class TrafficSample:
    """Son adımın yönlü yol parçası ölçümü. Araç yoksa hız None olur."""

    edge_id: str
    vehicle_count: int
    avg_speed_mps: float | None


class SumoAdapter(Protocol):
    """Sürücü, ağ yolunu kurulumda alır. Yaşam döngüsü contracts/sumo-adapter-v1.md içindedir."""

    def start(self, config: SumoRunConfig) -> None: ...
    def step(self) -> tuple[TrafficSample, ...]: ...
    def close(self) -> None: ...
