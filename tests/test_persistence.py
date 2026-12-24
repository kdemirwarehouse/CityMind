"""SQLite kalıcılığı (ADR-0011)."""

from backend.schemas import AnomalyRecord, TelemetryEvent
from backend.store import TelemetryStore


def event(number: int) -> TelemetryEvent:
    return TelemetryEvent(
        schema_version="1.0.0", event_id=f"00000000-0000-4000-8000-{number:012d}",
        sensor_id="traffic-1", zone_id="zone-a", sensor_type="traffic",
        timestamp=f"2026-12-25T00:00:{number:02d}Z", location={"lat": 38.67, "lon": 39.19},
        metrics={"congestion_index": 10.0, "avg_speed_kmh": 40.0, "vehicle_count": number},
    )


def reopen(store: TelemetryStore, path, **kwargs) -> TelemetryStore:
    store.close()
    return TelemetryStore(db_path=path, **kwargs)


def test_events_survive_restart_and_stay_unique(tmp_path):
    path = tmp_path / "db" / "citymind.db"
    store = TelemetryStore(db_path=path)
    assert store.add_telemetry_batch([event(1), event(2), event(1)]).accepted == 2
    store = reopen(store, path)
    assert store.get_latest_telemetry() == [event(2), event(1)]
    response = store.add_telemetry_batch([event(1), event(3)])
    assert (response.accepted, response.total_stored) == (1, 3)
    store.close()


def test_evicted_event_is_still_rejected(tmp_path):
    path = tmp_path / "citymind.db"
    store = TelemetryStore(max_telemetry=1, db_path=path)
    store.add_telemetry(event(1))
    store.add_telemetry(event(2))
    assert store.add_telemetry(event(1)).accepted == 0
    store = reopen(store, path, max_telemetry=1)
    assert store.get_latest_telemetry() == [event(2)]
    store.close()


def test_anomalies_survive_restart(tmp_path):
    path = tmp_path / "citymind.db"
    record = AnomalyRecord(
        event_id=event(1).event_id, sensor_id="traffic-1", zone_id="zone-a", sensor_type="traffic",
        metric_name="vehicle_count", value=999.0, is_anomaly=True, score=10.0, severity="high", baseline_mean=10.0,
        reason="test", detected_at="2026-12-25T00:00:01Z",
    )
    store = TelemetryStore(db_path=path)
    first = store.add_anomaly(record)
    store = reopen(store, path)
    assert store.get_anomalies() == [first]
    assert store.add_anomaly(record.model_copy(update={"reason": "ikinci"})) == first
    store.close()
