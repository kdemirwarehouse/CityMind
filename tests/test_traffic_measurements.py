"""KPI v1 ve ADR-0004 eşlemesini motor olmadan doğrular."""

from dataclasses import replace

import pytest

from simulator.sumo.adapter import TrafficSample
from simulator.sumo.measurements import Sensor, measurements
from simulator.sumo.scenario import load_scenario


def observe(speed, limit=10, elapsed=10):
    scenario = load_scenario()
    scenario = replace(scenario, run=replace(scenario.run, step_seconds=2))
    sensors = {
        key: Sensor("sumo:" + key, scenario.zone_id, 38.67, 39.2, 200, limit)
        for key in ("a", "b")
    }
    samples = (TrafficSample("a", 2, speed), TrafficSample("b", 0, None))
    stats = {
        "arrived_vehicles": 1, "total_travel_seconds": 4, "active_vehicles": 2,
        "avg_speed_mps": speed, "queue_vehicles": 2 if speed == 0 else 0,
        "avg_waiting_seconds": 0,
    }
    return measurements(scenario, "run", elapsed, samples, stats, sensors)


@pytest.mark.parametrize("speed, kmh, congestion", [(0, 0, 100), (4, 14.4, 60), (12, 43.2, 0)])
def test_traffic_and_kpi(speed, kmh, congestion):
    kpi, [event] = observe(speed)
    assert event["timestamp"] == kpi["timestamp"] == "2026-12-22T09:00:08Z"
    assert event["location"] == {"lat": 38.67, "lon": 39.2}
    assert event["metrics"] == {
        "vehicle_count": 2, "avg_speed_kmh": kmh, "congestion_index": congestion,
    }
    assert kpi["unfinished_trips"] == load_scenario().demand.count - 1
    assert kpi["edges"] == [
        {"edge_id": "a", "vehicle_count": 2, "density_vehicles_per_km": 10, "avg_speed_mps": speed},
        {"edge_id": "b", "vehicle_count": 0, "density_vehicles_per_km": 0, "avg_speed_mps": None},
    ]
    assert observe(speed)[1] == [event]
    assert observe(speed, elapsed=20)[1][0]["event_id"] != event["event_id"]


@pytest.mark.parametrize("speed, limit", [(None, 10), (4, None), (4, 0), (4, -1), (4, float("inf"))])
def test_unavailable_congestion_keeps_kpi_only(speed, limit):
    kpi, events = observe(speed, limit)
    assert events == []
    assert kpi["edges"][0]["avg_speed_mps"] == speed
    assert kpi["edges"][0]["density_vehicles_per_km"] == 10
