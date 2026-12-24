"""Ring talebi, ölçümü ve küçük ağda gerçek koşu (ADR-0010)."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from simulator.sumo.ring import measure, passengers
from simulator.sumo.ring_route import STOPS_FILE
from simulator.sumo.scenario import load_scenario


def test_passengers_only_ride_forward_and_are_repeatable():
    stops = [{"name": n} for n in ("kapı", "a", "b", "a", "kapı")]
    demand = passengers(stops, 3, window=(100, 200), every=10)
    assert demand == passengers(stops, 3, window=(100, 200), every=10)
    assert [second for second, _, _ in demand] == list(range(100, 200, 10))
    assert all(i < j and stops[i]["name"] != stops[j]["name"] for _, i, j in demand)


def test_stop_file_is_attributed_and_closes_the_loop():
    data = json.loads(STOPS_FILE.read_text(encoding="utf-8"))
    assert "OpenStreetMap" in data["attribution"] and data["order_source"].startswith("https://")
    assert data["stops"][0]["osm_node"] == data["stops"][-1]["osm_node"]


def test_waiting_includes_passengers_who_never_board(sumo_dir):
    trips = sumo_dir / "t.xml"
    trips.write_text(
        '<tripinfos><personinfo id="yolcu-0"><ride depart="111" arrival="171" duration="60"/></personinfo>'
        '<personinfo id="yolcu-1"><ride depart="-1" arrival="-1" duration="-1"/></personinfo>'
        '<tripinfo id="ring-0" arrival="500" duration="500" waitingTime="0"/>'
        '<tripinfo id="vehicle-1" arrival="-1" duration="9" waitingTime="4"/></tripinfos>',
        encoding="utf-8",
    )
    result = measure(trips, [(100, 0, 1), (200, 0, 1)], 1000, 300)
    assert result["mean_wait_s"] == (10 + 799) / 2
    assert result["boarded"] == result["completed"] == 1
    assert result["buses_needed"] == 2 and result["car_mean_waiting_s"] == 4
    assert result["stuck_buses"] == 0
    trips.write_text('<tripinfos><tripinfo id="ring-0" arrival="-1" duration="900" waitingTime="700" '
                     'stopTime="200"/></tripinfos>', encoding="utf-8")
    assert measure(trips, [(100, 0, 1)], 1000, 300)["stuck_buses"] == 1


sumo = pytest.importorskip("sumo")


def test_bus_picks_up_and_delivers_passengers(sumo_dir):
    """Düz bir yolda üç durak: gerçek SUMO koşusunda herkes biner ve iner."""
    from simulator.sumo.ring import simulate

    nodes, edges, network = (sumo_dir / n for n in ("n.nod.xml", "e.edg.xml", "map.net.xml"))
    nodes.write_text('<nodes><node id="a" x="0" y="0"/><node id="b" x="500" y="0"/>'
                     '<node id="c" x="1000" y="0"/></nodes>', encoding="utf-8")
    edges.write_text('<edges><edge id="ab" from="a" to="b" speed="10"/>'
                     '<edge id="bc" from="b" to="c" speed="10"/></edges>', encoding="utf-8")
    binary = "netconvert.exe" if sys.platform == "win32" else "netconvert"
    subprocess.run([Path(sumo.SUMO_HOME) / "bin" / binary, "--node-files", nodes, "--edge-files", edges,
                    "--output-file", network], check=True, timeout=30)
    cars = sumo_dir / "cars.rou.xml"
    cars.write_text("<routes/>", encoding="utf-8")
    stops = [{"id": f"durak-{i:02d}", "name": n, "lane": f"{edge}_0", "start": start, "end": start + 15}
             for i, (n, edge, start) in enumerate((("x", "ab", 50), ("y", "ab", 400), ("z", "bc", 400)))]
    base = load_scenario()
    scenario = replace(base, network=network, run=replace(base.run, duration_seconds=600))
    plan = {"stops": stops, "route": ["ab", "bc"]}
    result = simulate(scenario, plan, cars, [], "sabit", 2, window=(10, 60))
    assert result["boarded"] == result["completed"] == result["passengers"] == 5
    assert 0 <= result["mean_wait_s"] <= 240 and result["mean_tour_s"] > 100


def test_turnarounds_are_counted():
    from types import SimpleNamespace

    from simulator.sumo.ring_route import turnarounds

    def edge(a, b):
        return SimpleNamespace(getFromNode=lambda: SimpleNamespace(getID=lambda: a),
                               getToNode=lambda: SimpleNamespace(getID=lambda: b))

    assert turnarounds([edge("a", "b"), edge("b", "c")]) == 0
    assert turnarounds([edge("a", "b"), edge("b", "a"), edge("a", "d")]) == 1


def test_partial_results_merge_only_when_settings_match():
    from simulator.sumo.ring import merge

    first, second = {"net_sha256": "a", "runs": [1]}, {"net_sha256": "a", "runs": [2]}
    assert merge([first, second]) == {"net_sha256": "a", "runs": [1, 2]}
    with pytest.raises(ValueError):
        merge([first, {"net_sha256": "b", "runs": []}])
