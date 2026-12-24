"""Sinyal kuralı, ana yol talebi ve karşılaştırma koşusu (ADR-0008)."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from simulator.sumo.demand import generate_routes
from simulator.sumo.runtime import load_sumo
from simulator.sumo.scenario import Demand, load_scenario
from simulator.sumo.signal_control import (
    MAX_GREEN_S, MIN_GREEN_S, QueueController, is_green_phase, should_switch,
)


def test_rule_respects_minimum_and_maximum_green():
    assert not should_switch(MIN_GREEN_S - 1, 0, 9)  # en az yeşil dolmadı
    assert should_switch(MIN_GREEN_S, 0, 1)
    assert not should_switch(30, 4, 4)  # eşit kuyrukta faz korunur
    assert not should_switch(500, 3, 0)  # bekleyen yoksa değiştirme
    assert should_switch(MAX_GREEN_S, 9, 1)


def test_green_phase_detection():
    assert is_green_phase("GGrr") and is_green_phase("rrgg")
    assert not is_green_phase("yyrr") and not is_green_phase("rrrr")


sumo = pytest.importorskip("sumo")


@pytest.fixture
def cross(sumo_dir):
    """Ortasında ışık olan, ana yol sınıflı dört kollu ağ."""
    nodes, edges, network = (sumo_dir / n for n in ("n.nod.xml", "e.edg.xml", "map.net.xml"))
    nodes.write_text(
        '<nodes><node id="c" x="0" y="0" type="traffic_light"/><node id="w" x="-300" y="0"/>'
        '<node id="e" x="300" y="0"/><node id="s" x="0" y="-300"/><node id="n" x="0" y="300"/></nodes>',
        encoding="utf-8",
    )
    edges.write_text("<edges>" + "".join(
        f'<edge id="{a}{b}" from="{a}" to="{b}" type="highway.primary" speed="10"/>'
        for arm in "wesn" for a, b in ((arm, "c"), ("c", arm))
    ) + "</edges>", encoding="utf-8")
    binary = "netconvert.exe" if sys.platform == "win32" else "netconvert"
    subprocess.run([
        Path(sumo.SUMO_HOME) / "bin" / binary, "--node-files", nodes, "--edge-files", edges,
        "--no-turnarounds", "true", "--output-file", network,
    ], check=True, timeout=30)
    base = load_scenario()
    return replace(base, network=network, run=replace(base.run, duration_seconds=300),
                   demand=Demand("morning", 60, 2, "arterial", 500))


def test_arterial_trips_are_long_repeatable_and_cross_the_junction(cross, sumo_dir):
    _, lib, _ = load_sumo()
    net = lib.net.readNet(str(cross.network))
    first, second = sumo_dir / "a.rou.xml", sumo_dir / "b.rou.xml"
    generate_routes(net, cross, first)
    generate_routes(net, cross, second)
    assert first.read_bytes() == second.read_bytes()
    routes = [r.get("edges").split() for r in ET.parse(first).getroot().iterfind("vehicle/route")]
    assert len(routes) == 60
    assert all(route[0].endswith("c") and route[-1].startswith("c") for route in routes)


def test_controller_keeps_yellow_and_minimum_green(cross, sumo_dir):
    traci, lib, binary = load_sumo()
    net = lib.net.readNet(str(cross.network), withInternal=False)
    routes = sumo_dir / "r.rou.xml"
    generate_routes(net, cross, routes)
    traci.start([binary, "--net-file", str(cross.network), "--route-files", str(routes),
                 "--no-step-log", "--no-warnings"], label="test-signals")
    connection = traci.getConnection("test-signals")
    history = []
    try:
        controller = QueueController(connection, net, ["c"])
        for second in range(1, 301):
            connection.simulationStep()
            controller.step(second)
            history.append(connection.trafficlight.getRedYellowGreenState("c"))
    finally:
        connection.close()

    runs = []
    for state in history:
        if runs and runs[-1][0] == state:
            runs[-1][1] += 1
        else:
            runs.append([state, 1])
    complete = runs[1:-1]
    assert len(complete) >= 4, "Kural hiç faz değiştirmedi."
    assert all(length >= MIN_GREEN_S for state, length in complete if is_green_phase(state))
    assert all(length >= 3 for state, length in complete if "y" in state)
    for (before, _), (after, _) in zip(runs, runs[1:]):
        assert not any(a in "Gg" and b == "r" for a, b in zip(before, after)), "Sarısız kırmızı."


def test_comparison_uses_same_demand_for_both_methods(cross, sumo_dir):
    from simulator.sumo.compare import compare

    scenario = replace(cross, run=replace(cross.run, duration_seconds=200))
    results = compare(scenario, sumo_dir / "out", profiles=("normal",), seeds=(1, 2))
    runs = results["runs"]
    assert [(r["seed"], r["method"]) for r in runs] == [(1, "sabit"), (1, "kuyruk"), (2, "sabit"), (2, "kuyruk")]
    assert results["controlled_lights"] == 1
    for run_ in runs:
        assert run_["arrived"] + run_["unfinished"] == run_["planned"] == 34
        assert run_["mean_waiting_s"] >= 0 and run_["mean_queue"] >= 0
    assert compare(scenario, sumo_dir / "again", profiles=("normal",), seeds=(1, 2))["runs"] == runs


def test_training_learns_a_table_and_rl_joins_the_comparison(cross, sumo_dir):
    from simulator.sumo.compare import compare
    from simulator.sumo.train import epsilon_for, train

    scenario = replace(cross, run=replace(cross.run, duration_seconds=200))
    policy = train(scenario, sumo_dir / "train", rounds=2, profiles=("morning",))
    assert policy["q"] and policy["training"]["seeds"] == [101, 102]
    assert epsilon_for(0, 30) == 0.3 and epsilon_for(29, 30) == pytest.approx(0.02)
    runs = compare(scenario, sumo_dir / "eval", profiles=("normal",), seeds=(1,), policy=policy)["runs"]
    assert [r["method"] for r in runs] == ["sabit", "kuyruk", "rl"]
    assert "transitions" not in runs[-1]
