"""Harita ekranının okuma uçları (ADR-0007)."""

import json
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.store import TelemetryStore

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "contracts/telemetry_schema.json").read_text(encoding="utf-8")
)


def check(data, name):
    jsonschema.Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": SCHEMA["$defs"]}).validate(data)


def traffic(index, sensor, second, count, speed):
    return {
        "schema_version": "1.0.0",
        "event_id": f"00000000-0000-4000-8000-{index:012d}",
        "sensor_id": sensor,
        "zone_id": "z",
        "sensor_type": "traffic",
        "timestamp": f"2026-12-22T09:{second // 60:02d}:{second % 60:02d}Z",
        "location": {"lat": 38.67, "lon": 39.2},
        "metrics": {"vehicle_count": count, "avg_speed_kmh": speed, "congestion_index": 10},
    }


@pytest.fixture
def client(sumo_dir):
    with TestClient(create_app(TelemetryStore(), roads_path=sumo_dir / "roads.geojson")) as test_client:
        yield test_client


def test_traffic_keeps_latest_recent_reading_per_sensor(client):
    empty = client.get("/api/v1/map/traffic").json()
    check(empty, "MapTrafficResponse")
    assert empty["latest_timestamp"] is None and empty["items"] == []

    events = [
        traffic(1, "eski", 0, 9, 50), traffic(2, "a", 90, 5, 10),
        traffic(3, "a", 100, 3, 20), traffic(4, "b", 80, 1, 60),
    ]
    client.post("/api/v1/telemetry/batch", json={"events": events})
    data = client.get("/api/v1/map/traffic").json()
    check(data, "MapTrafficResponse")
    # Varsayılan: yalnızca en yeni ölçüm anı.
    assert [(i["sensor_id"], i["metrics"]["vehicle_count"]) for i in data["items"]] == [("a", 3)]
    assert data["latest_timestamp"] == "2026-12-22T09:01:40Z"
    wide = client.get("/api/v1/map/traffic", params={"max_age_seconds": 30}).json()
    assert [(i["sensor_id"], i["metrics"]["vehicle_count"]) for i in wide["items"]] == [("a", 3), ("b", 1)]
    assert (wide["vehicle_count"], wide["avg_speed_kmh"]) == (4, 30.0)


def test_alerts_carry_the_event_location(client):
    events = [traffic(i, "a", i, 10, 40) for i in range(12)] + [traffic(99, "a", 12, 500, 40)]
    client.post("/api/v1/telemetry/batch", json={"events": events})
    data = client.get("/api/v1/map/alerts").json()
    check(data, "MapAlertsResponse")
    assert data["count"] == 1
    assert data["items"][0]["anomaly"]["metric_name"] == "vehicle_count"
    assert data["items"][0]["location"] == {"lat": 38.67, "lon": 39.2}


def test_roads_report_missing_file_then_serve_it(client, sumo_dir):
    missing = client.get("/api/v1/map/roads")
    assert missing.status_code == 503
    check(missing.json(), "ErrorResponse")
    body = {"type": "FeatureCollection", "attribution": "© OpenStreetMap contributors", "features": []}
    (sumo_dir / "roads.geojson").write_text(json.dumps(body), encoding="utf-8")
    assert client.get("/api/v1/map/roads").json() == body


def test_newer_data_from_another_zone_does_not_hide_a_zone(client):
    campus = traffic(1, "sumo:kampus", 0, 4, 30)
    other = {**traffic(2, "bagimsiz", 50, 7, 40), "zone_id": "baska",
             "timestamp": "2026-12-24T12:00:00Z"}
    client.post("/api/v1/telemetry/batch", json={"events": [campus, other]})
    data = client.get("/api/v1/map/traffic").json()
    check(data, "MapTrafficResponse")
    assert [i["sensor_id"] for i in data["items"]] == ["bagimsiz", "sumo:kampus"]
    assert data["latest_timestamp"] == "2026-12-24T12:00:00Z"
