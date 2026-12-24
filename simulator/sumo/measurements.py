"""SUMO adımından eşzamanlı KPI satırı ve telemetri v1 olayları üretir."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from jsonschema import Draft202012Validator, ValidationError

from .adapter import TrafficSample
from .runtime import load_sumo
from .scenario import Scenario

_SCHEMA = Path(__file__).resolve().parents[2] / "contracts" / "telemetry_schema.json"
_VALIDATOR = Draft202012Validator(
    json.loads(_SCHEMA.read_text(encoding="utf-8")),
    format_checker=Draft202012Validator.FORMAT_CHECKER,
)


@dataclass(frozen=True)
class Sensor:
    sensor_id: str
    zone_id: str
    lat: float
    lon: float
    length_m: float
    speed_limit_mps: float | None


def sensor_id(zone_id: str, edge_id: str) -> str:
    """Yönlü yol parçasının sensör kimliği. Telemetri ve harita aynı kimliği kullanır."""
    return f"sumo:{zone_id}:{uuid5(NAMESPACE_URL, edge_id).hex}"


def build_sensors(
    net, edge_ids: Iterable[str], zone_id: str, geo: Callable[[float, float], tuple[float, float]]
) -> dict[str, Sensor]:
    """Her parçanın geometrik orta noktasını TraCI üzerinden WGS84'e dönüştürür."""
    try:
        projected = net.hasGeoProj()
    except KeyError:
        projected = False
    if not projected:
        raise ValueError("WGS84 konumu için ağda coğrafi projeksiyon gerekli.")

    geometry = load_sumo()[1].geomhelper
    sensors = {}
    for edge_id in sorted(set(edge_ids)):
        edge = net.getEdge(edge_id)
        length = edge.getLength()
        if not isfinite(length) or length <= 0:
            raise ValueError(f"Geçersiz yol uzunluğu: {edge_id}")
        shape = edge.getShape()
        # SUMO'nun sürüş uzunluğu ile çizginin geometrik uzunluğu farklı olabilir.
        shape_length = geometry.polyLength(shape)
        if not isfinite(shape_length) or shape_length <= 0:
            raise ValueError(f"Geçersiz yol geometrisi: {edge_id}")
        x, y = geometry.positionAtShapeOffset(shape, shape_length / 2)
        lon, lat = geo(x, y)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Geçersiz WGS84 konumu: {edge_id}")
        limit = edge.getSpeed()
        sensors[edge_id] = Sensor(
            sensor_id(zone_id, edge_id), zone_id, lat, lon, length,
            limit if limit is not None and isfinite(limit) and limit > 0 else None,
        )
    return sensors


def measurements(
    scenario: Scenario,
    run_id: str,
    elapsed_seconds: int,
    samples: tuple[TrafficSample, ...],
    vehicle_stats: dict,
    sensors: dict[str, Sensor],
) -> tuple[dict, list[dict]]:
    """Adımın başını etiketler. Ölçüm eksikse parça yalnızca KPI'da kalır."""
    start = datetime.fromisoformat(scenario.run.start_utc)
    step_start = start + timedelta(seconds=elapsed_seconds - scenario.run.step_seconds)
    timestamp = step_start.isoformat().replace("+00:00", "Z")
    edges = []
    events = []
    for sample in samples:
        sensor = sensors[sample.edge_id]
        count, speed = sample.vehicle_count, sample.avg_speed_mps
        if count == 0 or speed is None or not isfinite(speed) or speed < 0:
            speed = None
        edges.append({
            "edge_id": sample.edge_id,
            "vehicle_count": count,
            "density_vehicles_per_km": 1000 * count / sensor.length_m,
            "avg_speed_mps": speed,
        })
        limit = sensor.speed_limit_mps
        if speed is None or limit is None or not isfinite(limit) or limit <= 0:
            continue
        event = {
            "schema_version": "1.0.0",
            "event_id": str(uuid5(NAMESPACE_URL, f"sumo/{run_id}/{sensor.sensor_id}/{timestamp}")),
            "sensor_id": sensor.sensor_id,
            "zone_id": sensor.zone_id,
            "sensor_type": "traffic",
            "timestamp": timestamp,
            "location": {"lat": sensor.lat, "lon": sensor.lon},
            "metrics": {
                "vehicle_count": count,
                "avg_speed_kmh": 3.6 * speed,
                "congestion_index": 100 * max(0.0, 1 - speed / limit),
            },
        }
        try:
            _VALIDATOR.validate(event)
        except ValidationError as exc:
            raise ValueError(f"Geçersiz telemetri ({sample.edge_id}): {exc.message}") from exc
        events.append(event)

    kpi = {
        "schema_version": "1.0.0",
        "scenario_id": scenario.scenario_id,
        "timestamp": timestamp,
        "elapsed_seconds": elapsed_seconds,
        **vehicle_stats,
        "unfinished_trips": scenario.demand.count - vehicle_stats["arrived_vehicles"],
        "edges": edges,
    }
    return kpi, events
