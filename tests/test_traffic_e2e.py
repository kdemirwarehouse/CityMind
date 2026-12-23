"""Çevrimdışı WGS84 ağında gerçek SUMO ve bellek içi backend sınamaları."""

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from backend.main import create_app
from backend.store import TelemetryStore
from simulator.sumo.demand import generate_routes
from simulator.sumo.driver import TraciAdapter
from simulator.sumo.runtime import load_sumo
from simulator.sumo.scenario import Demand, load_scenario

sumo = pytest.importorskip("sumo")


@pytest.fixture
def corridor(sumo_dir):
    nodes = sumo_dir / "nodes.nod.xml"
    edges = sumo_dir / "edges.edg.xml"
    network = sumo_dir / "map.net.xml"
    nodes.write_text(
        '<nodes>' + ''.join(
            f'<node id="{i}" x="39.20{i}" y="38.67"/>' for i in range(4)
        ) + '</nodes>', encoding="utf-8",
    )
    edges.write_text(
        '<edges><edge id="a" from="0" to="1" allow="passenger" speed="10"/>'
        '<edge id="b" from="1" to="2" allow="passenger" speed="10"/>'
        '<edge id="c" from="2" to="3" allow="bus"/></edges>', encoding="utf-8",
    )
    binary = "netconvert.exe" if sys.platform == "win32" else "netconvert"
    subprocess.run([
        Path(sumo.SUMO_HOME) / "bin" / binary, "--proj.utm", "--node-files", nodes,
        "--edge-files", edges, "--output-file", network,
    ], check=True, timeout=30)
    base = load_scenario()
    return replace(base, network=network, run=replace(base.run, duration_seconds=61),
                   demand=Demand("normal", 2, 6), sample_seconds=2)


def test_real_driver(corridor, sumo_dir):
    _, lib, _ = load_sumo()
    routes = sumo_dir / "routes.xml"
    monitored = generate_routes(lib.net.readNet(str(corridor.network)), corridor, routes)
    assert monitored == ("a", "b")
    adapter = TraciAdapter(corridor.network, routes, monitored)
    try:
        adapter.start(corridor.run)
        visited = set()
        for _ in range(corridor.run.duration_seconds):
            samples = adapter.step()
            visited.update(s.edge_id for s in samples if s.avg_speed_mps and s.avg_speed_mps > 0)
            assert all(s.avg_speed_mps is None for s in samples if not s.vehicle_count)
        assert visited == {"a", "b"}
        assert adapter.vehicle_stats["arrived_vehicles"] == 2
        assert adapter.vehicle_stats["total_travel_seconds"] > 0
        with pytest.raises(StopIteration):
            adapter.step()
    finally:
        adapter.close()


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def test_repeat_and_deliver(corridor, sumo_dir):
    from simulator.sumo.run import run

    schema = Path(__file__).resolve().parents[1] / "contracts/telemetry_schema.json"
    validator = Draft202012Validator(json.loads(schema.read_bytes()),
                                     format_checker=Draft202012Validator.FORMAT_CHECKER)
    single, batch = sumo_dir / "single", sumo_dir / "batch"
    for output, suffix in [(single, ""), (batch, "/batch")]:
        store = TelemetryStore()
        with TestClient(create_app(custom_store=store)) as client:
            run(corridor, output, "http://testserver/api/v1/telemetry" + suffix, client)
        events = rows(output / "telemetry.jsonl")
        for event in events:
            validator.validate(event)
        ids = {event["event_id"] for event in events}
        assert len(ids) == len(events) > 1
        assert {str(event.event_id) for event in store.get_latest_telemetry()} == ids
        manifest = json.loads((output / "manifest.json").read_bytes())
        assert manifest["status"] == "completed"
        assert manifest["net_sha256"] == hashlib.sha256(corridor.network.read_bytes()).hexdigest()
        assert manifest["scenario"]["run"]["seed"] == corridor.run.seed
        assert manifest["sumo_version"] and manifest["run_id"]
    for name in ("telemetry.jsonl", "kpi.jsonl", "routes.rou.xml", "sensors.json"):
        assert (single / name).read_bytes() == (batch / name).read_bytes()
    kpis = rows(single / "kpi.jsonl")
    assert [k["elapsed_seconds"] for k in kpis] == [*range(2, 61, 2), 61]
    assert kpis[0]["unfinished_trips"] == 2
    assert kpis[-1]["unfinished_trips"] == 0
    assert kpis[-1]["arrived_vehicles"] == 2
    assert kpis[-1]["active_vehicles"] == 0
    assert len(events) == sum(e["vehicle_count"] > 0 for k in kpis for e in k["edges"])
