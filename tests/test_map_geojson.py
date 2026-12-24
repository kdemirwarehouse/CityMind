"""Haritadaki yol kimlikleri gerçek koşunun sensörleriyle eşleşmeli."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import jsonschema
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.store import TelemetryStore
from simulator.sumo.run import run
from simulator.sumo.scenario import Demand, load_scenario

sumo = pytest.importorskip("sumo")

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "contracts/telemetry_schema.json").read_text(encoding="utf-8")
)


def test_run_readings_match_exported_roads(sumo_dir):
    from simulator.sumo.geojson import road_collection

    nodes, edges, network = (sumo_dir / name for name in ("n.nod.xml", "e.edg.xml", "map.net.xml"))
    nodes.write_text(
        "<nodes>" + "".join(f'<node id="{i}" x="39.20{i}" y="38.67"/>' for i in range(3)) + "</nodes>",
        encoding="utf-8",
    )
    edges.write_text(
        '<edges><edge id="a" from="0" to="1" allow="passenger" speed="10"/>'
        '<edge id="b" from="1" to="2" allow="passenger" speed="10"/>'
        '<edge id="yaya" from="2" to="0" allow="pedestrian"/></edges>', encoding="utf-8",
    )
    binary = "netconvert.exe" if sys.platform == "win32" else "netconvert"
    subprocess.run([
        Path(sumo.SUMO_HOME) / "bin" / binary, "--proj.utm", "--node-files", nodes,
        "--edge-files", edges, "--output-file", network,
    ], check=True, timeout=30)

    roads = road_collection(network, "firat-elazig")
    jsonschema.Draft202012Validator(
        {"$ref": "#/$defs/RoadCollection", "$defs": SCHEMA["$defs"]}
    ).validate(roads)
    by_sensor = {f["properties"]["sensor_id"]: f for f in roads["features"]}
    assert [f["properties"]["edge_id"] for f in roads["features"]] == ["a", "b"]
    assert roads["features"][0]["geometry"]["coordinates"][0] == pytest.approx([39.2, 38.67], abs=1e-4)

    base = load_scenario()
    scenario = replace(base, network=network, run=replace(base.run, duration_seconds=30),
                       demand=Demand("normal", 2, 6), sample_seconds=2)
    with TestClient(create_app(TelemetryStore())) as client:
        run(scenario, sumo_dir / "out", "http://testserver/api/v1/telemetry/batch", client)
        data = client.get("/api/v1/map/traffic", params={"max_age_seconds": 3600}).json()
        now = client.get("/api/v1/map/traffic").json()
    assert data["items"]
    # Harita, son ölçüm anında ağda olandan fazla araç gösteremez.
    rows = [json.loads(line) for line in (sumo_dir / "out" / "kpi.jsonl").read_text(encoding="utf-8").splitlines()]
    last = next(row for row in reversed(rows) if row["timestamp"] == now["latest_timestamp"])
    assert 0 < now["vehicle_count"] <= last["active_vehicles"]
    assert {item["sensor_id"] for item in data["items"]} <= set(by_sensor)
