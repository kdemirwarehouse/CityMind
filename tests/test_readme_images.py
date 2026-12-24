"""README görsel betiğini küçük, çevrimdışı ve ışıklı bir ağda sınar."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("matplotlib")
sumo = pytest.importorskip("sumo")

from scripts import readme_images


def row(elapsed, active, waiting, arrived, unfinished, queue=0):
    return {
        "elapsed_seconds": elapsed, "active_vehicles": active, "queue_vehicles": queue,
        "avg_waiting_seconds": waiting, "arrived_vehicles": arrived, "unfinished_trips": unfinished,
    }


def test_summarize_uses_last_counters_and_skips_missing_waiting():
    summary = readme_images.summarize([row(10, 3, None, 0, 5, 2), row(20, 1, 1.5, 4, 1)])
    assert summary == {
        "duration_seconds": 20, "planned_trips": 5, "arrived_vehicles": 4, "unfinished_trips": 1,
        "max_active_vehicles": 3, "max_queue_vehicles": 2, "max_avg_waiting_seconds": 1.5,
    }


def test_empty_kpi_is_rejected(sumo_dir):
    path = sumo_dir / "kpi.jsonl"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        readme_images.read_kpi(path)


def test_missing_network_is_reported(sumo_dir):
    with pytest.raises(FileNotFoundError):
        readme_images.build(sumo_dir / "yok.net.xml", sumo_dir / "yok.osm", sumo_dir, sumo_dir)


@pytest.fixture
def signalled_cross(sumo_dir):
    """Ortasında ışık bulunan dört kollu ağ ve kampüs alanı içeren OSM."""
    nodes = sumo_dir / "nodes.nod.xml"
    edges = sumo_dir / "edges.edg.xml"
    nodes.write_text(
        '<nodes><node id="c" x="39.200" y="38.670" type="traffic_light"/>'
        '<node id="w" x="39.198" y="38.670"/><node id="e" x="39.202" y="38.670"/>'
        '<node id="s" x="39.200" y="38.668"/><node id="n" x="39.200" y="38.672"/></nodes>',
        encoding="utf-8",
    )
    edges.write_text("<edges>" + "".join(
        f'<edge id="{a}{b}" from="{a}" to="{b}" allow="passenger" speed="10"/>'
        for arm in "wesn" for a, b in ((arm, "c"), ("c", arm))
    ) + "</edges>", encoding="utf-8")
    network = sumo_dir / "map.net.xml"
    binary = "netconvert.exe" if sys.platform == "win32" else "netconvert"
    subprocess.run([
        Path(sumo.SUMO_HOME) / "bin" / binary, "--proj.utm", "--node-files", nodes,
        "--edge-files", edges, "--output-file", network,
    ], check=True, timeout=30)
    osm = sumo_dir / "map.osm"
    osm.write_text(
        '<osm><node id="1" lon="39.199" lat="38.669"/><node id="2" lon="39.201" lat="38.669"/>'
        '<node id="3" lon="39.201" lat="38.671"/><way id="9"><nd ref="1"/><nd ref="2"/><nd ref="3"/>'
        '<nd ref="1"/><tag k="amenity" v="university"/><tag k="name" v="Fırat Üniversitesi"/>'
        '</way></osm>', encoding="utf-8",
    )
    return network, osm


def test_build_from_real_runs(signalled_cross, sumo_dir):
    network, osm = signalled_cross
    images = sumo_dir / "images"
    readme_images.build(network, osm, sumo_dir / "runs", images)

    for name in ("harita.png", "profiller.png"):
        assert (images / name).read_bytes().startswith(b"\x89PNG")
    signals = json.loads((images / "sinyaller.json").read_text(encoding="utf-8"))
    assert [(s["etiket"], s["junction_id"]) for s in signals] == [("K1", "c")]
    assert signals[0]["lat"] == pytest.approx(38.670, abs=1e-4)
    assert signals[0]["lon"] == pytest.approx(39.200, abs=1e-4)

    summary = json.loads((images / "profil-ozeti.json").read_text(encoding="utf-8"))
    assert list(summary["profiller"]) == list(readme_images.PROFILES)
    for profile, values in summary["profiller"].items():
        kpi = readme_images.read_kpi(sumo_dir / "runs" / profile / "kpi.jsonl")
        assert values["arrived_vehicles"] == kpi[-1]["arrived_vehicles"]
        assert 0 < values["routes_through_signals"] <= values["planned_trips"]

    # İkinci çalıştırma eski koşuların üzerine yazabilmeli ve aynı sayıları vermeli.
    first = (images / "profil-ozeti.json").read_bytes()
    readme_images.build(network, osm, sumo_dir / "runs", images)
    assert (images / "profil-ozeti.json").read_bytes() == first
