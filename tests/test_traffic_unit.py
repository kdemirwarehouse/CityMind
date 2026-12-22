"""Trafik senaryosu ve TraCI adaptörü için SUMO gerektirmeyen sınamalar."""

import json
import sys
from dataclasses import replace
from unittest.mock import Mock
from xml.etree import ElementTree as ET

import pytest

from simulator.sumo import driver, runtime
from simulator.sumo.adapter import TrafficSample
from simulator.sumo.demand import generate_routes
from simulator.sumo.scenario import DEFAULT_SCENARIO, load_scenario


@pytest.mark.parametrize("profile, interval", [
    ("morning", 2), ("normal", 6), ("evening", 3), ("low", 12),
])
def test_departure_before_end(sumo_dir, profile, interval):
    data = json.loads(DEFAULT_SCENARIO.read_text(encoding="utf-8"))
    data["run"]["duration_seconds"] = 13
    data["demand"] = {"profile": profile}
    path = sumo_dir / "scenario.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    demand = load_scenario(path).demand
    assert (demand.interval_seconds, demand.count) == (interval, 12 // interval + 1)


@pytest.mark.parametrize("change", [
    {"zone_id": "a b"}, {"sample_seconds": True}, {"sample_seconds": 3},
    {"sample_seconds": 14}, {"demand": {"profile": "unknown"}},
    {"demand": {"profile": "normal", "count": 3}},
    {"demand": {"profile": "normal", "interval_seconds": 0}},
])
def test_invalid_scenario(sumo_dir, change):
    data = json.loads(DEFAULT_SCENARIO.read_text(encoding="utf-8"))
    data["run"].update(duration_seconds=12, step_seconds=2)
    path = sumo_dir / "scenario.json"
    path.write_text(json.dumps(data | change), encoding="utf-8")
    with pytest.raises(ValueError):
        load_scenario(path)


def test_routes_respect_permissions_and_components(sumo_dir):
    net = Mock()
    a, b, c, d, blocked = edges = [Mock() for _ in range(5)]
    for edge, name in zip(edges, "abcdx"):
        edge.getID.return_value = name
        edge.allows.return_value = edge is not blocked
        edge.getAllowedOutgoing.return_value = []
    a.getAllowedOutgoing.return_value = [a, b, blocked]
    c.getAllowedOutgoing.return_value = [d]
    net.getEdges.return_value = edges
    net.getShortestPath.side_effect = lambda src, dst, vClass: ([src, dst], 1)
    path = sumo_dir / "routes.xml"
    scenario = load_scenario()
    assert generate_routes(net, scenario, path) == ("a", "b", "c", "d")
    first = path.read_bytes()
    root = ET.parse(path)
    assert {r.get("edges") for r in root.findall("vehicle/route")} == {"a b", "c d"}
    assert [int(v.get("depart")) for v in root.findall("vehicle")] == list(range(0, 180, 6))
    net.getEdges.assert_called_once_with(withInternal=False)
    blocked.allows.assert_called_once_with("passenger")
    net.getEdges.return_value = edges[::-1]
    generate_routes(net, scenario, path)
    assert path.read_bytes() == first
    generate_routes(net, replace(scenario, run=replace(scenario.run, seed=7)), path)
    assert path.read_bytes() != first
    net.getEdges.return_value = [a, blocked]
    with pytest.raises(ValueError, match="passenger"):
        generate_routes(net, scenario, path)


@pytest.fixture
def motor(monkeypatch):
    traci, lib, process = Mock(), Mock(), Mock()
    conn = traci.connect.return_value
    conn.getVersion.return_value = (1, "test")
    monkeypatch.setattr(driver, "load_sumo", lambda: (traci, lib, "sumo"))
    monkeypatch.setattr(driver.subprocess, "Popen", Mock(return_value=process))
    adapter = driver.TraciAdapter(DEFAULT_SCENARIO, DEFAULT_SCENARIO, ["b", "a", "b"])
    return adapter, traci, process


def test_steps_and_vehicle_statistics(motor):
    adapter, traci, _ = motor
    config = replace(load_scenario().run, step_seconds=2, duration_seconds=6)
    with pytest.raises(RuntimeError):
        adapter.step()
    adapter.start(config)
    with pytest.raises(RuntimeError):
        adapter.start(config)
    conn, tc = traci.connect.return_value, traci.constants
    conn.simulation.getSubscriptionResults.side_effect = [
        {tc.VAR_DEPARTED_VEHICLES_IDS: dep, tc.VAR_ARRIVED_VEHICLES_IDS: arr}
        for dep, arr in [(["x", "y"], []), ([], ["x"]), ([], ["y"])]
    ]
    conn.edge.getAllSubscriptionResults.return_value = {
        "b": {tc.LAST_STEP_VEHICLE_NUMBER: 0, tc.LAST_STEP_MEAN_SPEED: 12},
        "a": {tc.LAST_STEP_VEHICLE_NUMBER: 1, tc.LAST_STEP_MEAN_SPEED: 0},
    }
    conn.vehicle.getAllSubscriptionResults.side_effect = [{
        "x": {tc.VAR_SPEED: 0, tc.VAR_WAITING_TIME: 2},
        "y": {tc.VAR_SPEED: 0.1, tc.VAR_WAITING_TIME: 0},
    }, {}]
    assert adapter.step() == (TrafficSample("a", 1, 0), TrafficSample("b", 0, None))
    assert adapter.vehicle_stats == {
        "active_vehicles": 2, "avg_speed_mps": 0.05, "queue_vehicles": 1,
        "avg_waiting_seconds": 1, "arrived_vehicles": 0, "total_travel_seconds": 0,
    }
    adapter.step()
    adapter.step()
    assert adapter.vehicle_stats == {
        "active_vehicles": 0, "avg_speed_mps": None, "queue_vehicles": 0,
        "avg_waiting_seconds": None, "arrived_vehicles": 2, "total_travel_seconds": 6,
    }
    with pytest.raises(StopIteration):
        adapter.step()
    assert conn.simulationStep.call_count == 3
    adapter.close()
    adapter.close()
    conn.close.assert_called_once()


@pytest.mark.parametrize("startup", [True, False])
def test_motor_failure_reaps_process_without_retry(motor, startup):
    adapter, traci, process = motor
    process.poll.return_value = None
    conn = traci.connect.return_value
    if startup:
        traci.connect.side_effect = OSError("offline")
    else:
        conn.simulationStep.side_effect = OSError("offline")
    with pytest.raises(RuntimeError, match="offline"):
        adapter.start(load_scenario().run)
        adapter.step()
    adapter.close()
    with pytest.raises(RuntimeError):
        adapter.step()
    assert conn.simulationStep.call_count == (0 if startup else 1)
    assert traci.connect.call_count == 1
    process.kill.assert_called_once()
    process.wait.assert_called_with()


def test_missing_sumo(monkeypatch):
    monkeypatch.setitem(sys.modules, "sumo", None)
    with pytest.raises(RuntimeError, match="eclipse-sumo"):
        runtime.load_sumo()
