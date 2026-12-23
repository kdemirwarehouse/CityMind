"""Gerçek HTTP ve SUMO olmadan teslimat ve dosya koruma sınamaları."""

import json
from dataclasses import replace
from unittest.mock import Mock

import httpx
import pytest

from simulator.sumo import run
from simulator.sumo.adapter import TrafficSample
from simulator.sumo.measurements import Sensor
from simulator.sumo.scenario import Demand, load_scenario


@pytest.mark.parametrize("first_status", [429, 422])
def test_delivery_and_local_recording(sumo_dir, monkeypatch, first_status):
    network = sumo_dir / "map.net.xml"
    network.write_bytes(b"<net/>")
    output = sumo_dir / "out"
    base = load_scenario()
    scenario = replace(base, network=network, run=replace(base.run, duration_seconds=2),
                       sample_seconds=1, demand=Demand("normal", 1, 6))
    adapter = Mock(version="test", vehicle_stats={
        "active_vehicles": 1, "arrived_vehicles": 0, "total_travel_seconds": 0,
        "avg_speed_mps": 5, "queue_vehicles": 0, "avg_waiting_seconds": 0,
    })
    adapter.step.return_value = (TrafficSample("a", 1, 5),)
    sensor = Sensor("sumo:a", scenario.zone_id, 38.67, 39.2, 200, 10)
    monkeypatch.setattr(run, "load_sumo", Mock(return_value=(None, Mock(), None)))
    monkeypatch.setattr(run, "generate_routes", Mock(return_value=("a",)))
    monkeypatch.setattr(run, "TraciAdapter", Mock(return_value=adapter))
    monkeypatch.setattr(run, "build_sensors", Mock(return_value={"a": sensor}))
    waits, received = [], []
    monkeypatch.setattr("simulator.main.time.sleep", waits.append)

    def respond(request):
        received.append(json.loads(request.content)["event_id"])
        if len(received) == 1:
            return httpx.Response(first_status, headers={"Retry-After": "3"})
        return httpx.Response(202)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        endpoint = "http://testserver/api/v1/telemetry"
        if first_status == 422:
            with pytest.raises(RuntimeError, match="gönderilemedi"):
                run.run(scenario, output, endpoint, client)
        else:
            run.run(scenario, output, endpoint, client)
        assert not client.is_closed
    adapter.close.assert_called_once()
    manifest = json.loads((output / "manifest.json").read_bytes())
    telemetry = output / "telemetry.jsonl"
    original = telemetry.read_bytes()
    first, second = [json.loads(line)["event_id"] for line in original.splitlines()]
    assert first != second
    if first_status == 429:
        assert manifest["status"] == "completed"
        assert len(waits) == 1 and waits[0] >= 3
        assert received == [first, first, second]
    else:
        assert manifest["status"] == "failed"
        assert waits == []
        assert received == [first, second]
    with pytest.raises(ValueError, match="boş"):
        run.run(scenario, output)
    assert telemetry.read_bytes() == original
