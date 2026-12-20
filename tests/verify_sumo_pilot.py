"""Hazırlanmış Fırat ağıyla isteğe bağlı SUMO geçiş testi.

Depo kökünde python -m pytest -q tests/verify_sumo_pilot.py ile çalışır.
Genel test paketi OSM arşivi veya SUMO kurulumu gerektirmez.
"""

import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from simulator.sumo.analysis import analyze_net, analyze_osm


def test_controlled_junctions_allow_vehicle_passage(sumo_dir: Path) -> None:
    pilot = Path("build/firat-v2")
    manifest = json.loads((pilot / "manifest.json").read_text(encoding="utf-8"))
    osm = analyze_osm(pilot / "map.osm")
    network = pilot / "map.net.xml"
    junctions = analyze_net(network)["signal_junctions"]
    assert junctions
    assert {f"signal_{node}" for node in manifest["signal_joins"]} <= junctions.keys()
    assert not set(osm["signal_crossing_ids"]).intersection(junctions)

    net = ET.parse(network)
    edges = {e.attrib["id"]: e.attrib["to"] for e in net.findall("edge[@from]")}
    plans = {p.attrib["id"]: p.findall("phase") for p in net.findall("tlLogic")}
    routes = ET.Element("routes")
    selected = set()
    for link in net.findall("connection[@tl]"):
        source, target = link.attrib["from"], link.attrib["to"]
        node = edges.get(source)
        if node not in junctions or target not in edges:
            continue
        index = int(link.attrib["linkIndex"])
        states = {p.attrib["state"][index] for p in plans[link.attrib["tl"]]}
        assert "r" in states and states.intersection("gG"), (node, states)
        if node in selected:
            continue
        selected.add(node)
        vehicle = ET.SubElement(
            routes, "vehicle", id=node, depart=str(len(selected) * 100),
            departLane=link.attrib["fromLane"],
        )
        ET.SubElement(vehicle, "route", edges=f"{source} {target}")
    assert selected == junctions.keys()

    requests = sumo_dir / "check.rou.xml"
    results = sumo_dir / "trips.xml"
    ET.ElementTree(routes).write(requests, encoding="utf-8")
    subprocess.run([
        "sumo", "-c", str(pilot / "run.sumocfg"), "--route-files", str(requests),
        "--no-step-log", "--time-to-teleport", "-1", "--tripinfo-output", str(results),
    ], check=True, timeout=120)
    trips = ET.parse(results).findall("tripinfo")
    assert {trip.attrib["id"] for trip in trips} == selected
    assert all(float(t.attrib["arrival"]) > 0 and not t.get("vaporized") for t in trips)
