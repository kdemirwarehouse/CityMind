"""Ambulans önceliği: yeşil verir, en az yeşili ve sarıyı korur (ADR-0012)."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from simulator.sumo.runtime import load_sumo
from simulator.sumo.scenario import Demand, load_scenario
from simulator.sumo.signal_control import MIN_GREEN_S, is_green_phase

sumo = pytest.importorskip("sumo")

from simulator.sumo import ambulance  # noqa: E402

CONFIG = {"origin_edge": "wc", "destination_edge": "ce", "depart_s": 20}


@pytest.fixture
def cross(sumo_dir):
    """Işıklı dört kollu ağ; ambulans batıdan doğuya geçer."""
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
    return replace(base, network=network, run=replace(base.run, duration_seconds=200),
                   demand=Demand("normal", 20, 6, "arterial", 500))


def drive(scenario, sumo_dir, priority_on, depart):
    """Ambulans tek başına; her saniyenin ışık durumunu döndürür."""
    traci, _, binary = load_sumo()
    routes = sumo_dir / "amb.rou.xml"
    ambulance.write_ambulance({**CONFIG, "depart_s": depart}, routes)
    traci.start([binary, "--net-file", str(scenario.network), "--route-files", str(routes),
                 "--no-step-log", "--no-warnings"], label="test-ambulance")
    connection = traci.getConnection("test-ambulance")
    states, arrived = [], None
    try:
        controller = ambulance.Priority(connection, ["c"]) if priority_on else None
        for second in range(1, 201):
            connection.simulationStep()
            # Bu adımda uygulanan durum: kural bir sonraki adımı değiştirmeden önce okunur.
            states.append(connection.trafficlight.getRedYellowGreenState("c"))
            if controller:
                controller.step(second)
            if arrived is None and ambulance.AMBULANCE in connection.simulation.getArrivedIDList():
                arrived = second
    finally:
        connection.close()
    return states, arrived


def phases(states):
    runs = []
    for state in states:
        if runs and runs[-1][0] == state:
            runs[-1][1] += 1
        else:
            runs.append([state, 1])
    return runs


def test_priority_helps_and_keeps_minimum_green_and_yellow(cross, sumo_dir):
    gains = []
    # Ambulans ışığa farklı fazlarda ulaşsın diye değişik kalkış anları.
    for depart in range(1, 92, 9):
        off_states, off = drive(cross, sumo_dir, False, depart)
        states, on = drive(cross, sumo_dir, True, depart)
        gains.append(off - on)
        yellow = max(length for state, length in phases(off_states)[1:-1] if "y" in state)
        complete = phases(states)[1:-1]
        assert all(length >= MIN_GREEN_S for state, length in complete if is_green_phase(state))
        assert all(length == yellow for state, length in complete if "y" in state), "Sarı süresi değişti."
        for (before, _), (after, _) in zip(phases(states), phases(states)[1:]):
            assert not any(a in "Gg" and b == "r" for a, b in zip(before, after)), "Sarısız kırmızı."
    assert min(gains) >= 0 and max(gains) > 0, gains


def test_off_and_on_share_traffic_and_record_a_replay(cross, sumo_dir):
    results = ambulance.run(cross, sumo_dir / "out", CONFIG, ["c"], profiles=("normal",), seeds=(1, 2))
    runs = results["runs"]
    assert [(r["seed"], r["method"]) for r in runs] == [(1, "kapali"), (1, "acik"), (2, "kapali"), (2, "acik")]
    assert all(r["ambulance_s"] > 0 and r["mean_queue"] >= 0 for r in runs)
    assert ambulance.route_of(cross, CONFIG) == ["wc", "ce"]


def test_measure_leaves_unarrived_ambulance_empty(sumo_dir):
    trips, summary = sumo_dir / "t.xml", sumo_dir / "s.xml"
    trips.write_text(
        '<tripinfos><tripinfo id="ambulans" arrival="-1" departDelay="0" duration="9" waitingTime="3"/>'
        '<tripinfo id="veh_0" arrival="50" waitingTime="4"/></tripinfos>', encoding="utf-8")
    summary.write_text('<summary><step halting="2"/><step halting="0"/></summary>', encoding="utf-8")
    result = ambulance.measure(trips, summary, 2)
    assert result["ambulance_s"] is None and result["others_waiting_s"] == 4
    assert result["mean_queue"] == 1 and result["others_arrived"] == 1
