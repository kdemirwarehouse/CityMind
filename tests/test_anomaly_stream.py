"""Alım akışında anomali tespiti (ADR-0005)."""

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.store import TelemetryStore
from ml import DetectorConfig, StreamingAnomalyDetector


def reading(sensor_id, value):
    return {
        "sensor_id": sensor_id, "zone_id": "z", "sensor_type": "energy",
        "metrics": {"load_kw": value},
    }


def test_detector_drops_least_recently_updated_series():
    detector = StreamingAnomalyDetector(DetectorConfig(max_series=2))
    for sensor in ("a", "b", "a", "c"):
        detector.evaluate_event(reading(sensor, 1.0))
    assert detector.get_window_values("a", "load_kw") == [1.0, 1.0]
    assert detector.get_window_values("b", "load_kw") == []
    assert detector.get_window_values("c", "load_kw") == [1.0]


def event(index, load_kw, sensor_id="energy-a-01"):
    return {
        "schema_version": "1.0.0",
        "event_id": f"00000000-0000-4000-8000-{index:012d}",
        "sensor_id": sensor_id,
        "zone_id": "zone-a",
        "sensor_type": "energy",
        "timestamp": "2026-12-20T09:00:00Z",
        "location": {"lat": 41.0, "lon": 29.0},
        "metrics": {"load_kw": load_kw, "voltage_v": 230.0, "renewable_ratio": 0.2},
    }


NORMAL = [event(i, 100.0 + i % 3) for i in range(12)]
SPIKE = event(99, 900.0)


@pytest.fixture
def detector():
    return StreamingAnomalyDetector()


@pytest.fixture
def client(detector):
    with TestClient(create_app(TelemetryStore(detector=detector))) as test_client:
        yield test_client


def anomalies(client):
    return client.get("/api/v1/anomalies").json()["items"]


def test_single_ingest_publishes_only_anomalies(client):
    for reading_ in NORMAL:
        assert client.post("/api/v1/telemetry", json=reading_).status_code == 201
    assert anomalies(client) == []
    client.post("/api/v1/telemetry", json=SPIKE)
    [record] = anomalies(client)
    assert (record["event_id"], record["metric_name"], record["is_anomaly"]) == (
        SPIKE["event_id"], "load_kw", True,
    )


def test_resent_events_are_not_evaluated_again(client, detector):
    batch = {"events": [*NORMAL, SPIKE, SPIKE]}
    assert client.post("/api/v1/telemetry/batch", json=batch).json()["accepted"] == 13
    window = detector.get_window_values("energy-a-01", "load_kw")
    before = anomalies(client)
    assert len(window) == 12 and len(before) == 1

    assert client.post("/api/v1/telemetry/batch", json=batch).json()["accepted"] == 0
    assert client.post("/api/v1/telemetry", json=NORMAL[0]).json()["accepted"] == 0
    assert detector.get_window_values("energy-a-01", "load_kw") == window
    assert anomalies(client) == before


def test_detector_failure_does_not_lose_telemetry(client, detector, monkeypatch):
    def fail(_):
        raise RuntimeError("bozuk dedektör")

    monkeypatch.setattr(detector, "evaluate_event", fail)
    assert client.post("/api/v1/telemetry", json=SPIKE).status_code == 201
    assert client.get("/health").json()["telemetry_count"] == 1


def flags(values, **config):
    detector = StreamingAnomalyDetector(DetectorConfig(**config))
    return [detector.evaluate_event(reading("s", value))[0] for value in values]


def test_steady_trend_is_not_an_anomaly_but_a_jump_is():
    rising = [100.0 + 20 * i for i in range(40)]
    assert not any(result.is_anomaly for result in flags(rising))
    *_, last = flags([*rising, 3000.0])
    assert last.is_anomaly and last.severity == "critical"
    assert last.baseline_mean == pytest.approx(900.0)


def test_lasting_level_change_stops_alarming():
    values = [100.0] * 10 + [300.0] * 20
    alarms = [result.is_anomaly for result in flags(values)]
    assert alarms[10:15] == [True] * 5
    assert not any(alarms[15:])


def test_scale_has_a_relative_floor():
    # Sabit seride ölçek medyanın %5'idir: eşik 8 için %40'lık sapma sınırdır.
    assert not flags([100.0] * 10 + [139.0])[-1].is_anomaly
    assert flags([100.0] * 10 + [141.0])[-1].is_anomaly
