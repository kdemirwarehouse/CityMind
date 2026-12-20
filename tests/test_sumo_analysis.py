"""Kavramsal XML örnekleriyle OSM ve SUMO ölçüm kurallarını sınar."""

from pathlib import Path

import pytest

from simulator.sumo.analysis import analyze_net, analyze_osm


def test_osm_counts_highways_and_signal_nodes_separately(sumo_dir: Path) -> None:
    path = sumo_dir / "tags.osm"
    path.write_text("""
        <osm>
          <bounds minlon="0" minlat="0" maxlon="1" maxlat="1"/>
          <node id="1" lat="0" lon="1"><tag k="highway" v="traffic_signals"/></node>
          <node id="2"><tag k="crossing" v="traffic_signals"/></node>
          <node id="6" lat="2" lon="1"><tag k="highway" v="traffic_signals"/></node>
          <way id="3"><tag k="highway" v="service"/></way>
          <way id="4"><tag k="highway" v="footway"/></way>
          <way id="5"><tag k="building" v="yes"/></way>
        </osm>
    """, encoding="utf-8")
    result = analyze_osm(path)
    assert result["highway_ways"] == 2
    assert result["ways_by_highway"] == {"service": 1, "footway": 1}
    assert result["signal_node_ids"] == ["1", "6"]
    assert result["in_bounds_signal_node_ids"] == ["1"]
    assert result["signal_crossing_ids"] == ["2"]
    assert result["signal_nodes"] == 2


def test_net_counts_distinct_neighbours_and_weak_components(sumo_dir: Path) -> None:
    path = sumo_dir / "graph.net.xml"
    path.write_text("""
        <net>
          <junction id="A" type="traffic_light"/>
          <junction id="B" type="traffic_light_right_on_red"/>
          <junction id="C" type="priority"/>
          <junction id="D" type="priority"/>
          <junction id="E" type="dead_end"/>
          <junction id="F" type="dead_end"/>
          <junction id=":A_0" type="internal"/>
          <edge id="1" type="r" from="A" to="B"><lane length="2"/><lane length="2"/></edge>
          <edge id="2" type="r" from="B" to="A"><lane length="2"/></edge>
          <edge id="3" type="r" from="C" to="A"><lane length="3"/></edge>
          <edge id="4" type="r" from="A" to="D"><lane length="4"/></edge>
          <edge id="5" type="s" from="E" to="F"><lane length="5.5"/></edge>
          <edge id=":A_0" function="internal"><lane length="1"/></edge>
          <tlLogic id="x" programID="1"><phase duration="20" state="Gr"/></tlLogic>
          <tlLogic id="x" programID="2"><phase duration="10" state="rG"/></tlLogic>
          <connection from="2" to="4" fromLane="0" toLane="0" tl="x" linkIndex="0"/>
          <connection from="3" to="1" fromLane="0" toLane="1" tl="x" linkIndex="1"/>
        </net>
    """, encoding="utf-8")
    result = analyze_net(path)
    assert result["directed_edges"] == 5
    assert result["edges_by_type"] == {"r": 4, "s": 1}
    assert result["directed_length_m"] == 16.5
    assert result["nodes"] == 6
    assert result["nodes_by_degree"] == {"1": 5, "3": 1}
    assert result["junction_candidates"] == 1
    assert result["signal_nodes"] == 2
    assert result["signal_node_ids"] == ["A", "B"]
    assert result["signal_candidates"] == 1
    assert result["signal_candidate_ids"] == ["A"]
    assert result["signal_junctions"] == {
        "A": {"neighbors": ["B", "C", "D"], "controlled_connections": 2, "controller_ids": ["x"]}
    }
    assert result["controllers"] == 1
    assert result["controller_ids"] == ["x"]
    assert result["weak_components"] == 2
    assert result["largest_component_nodes"] == 4


@pytest.mark.parametrize(("controller", "index", "target", "lane", "phases"), [
    ("missing", "0", "out", "0", '<phase state="G"/>'),
    ("x", "-1", "out", "0", '<phase state="G"/>'),
    ("x", "bad", "out", "0", '<phase state="G"/>'),
    ("x", "1", "out", "0", '<phase state="Gr"/><phase state="G"/>'),
    ("x", "0", "out", "0", ""),
    ("x", "0", "out", "0", "<phase/>"),
    ("x", "0", "wrong_direction", "0", '<phase state="G"/>'),
    ("x", "0", ":A", "0", '<phase state="G"/>'),
    ("x", "0", "out", "1", '<phase state="G"/>'),
    ("x", "0", "out", "2", '<phase state="G"/>'),
])
def test_signal_requires_controlled_vehicle_connection(
    sumo_dir: Path, controller: str, index: str, target: str, lane: str, phases: str,
) -> None:
    path = sumo_dir / "invalid-signal.net.xml"
    path.write_text(f"""
        <net>
          <junction id="A" type="traffic_light"/>
          <junction id="B"/><junction id="C"/><junction id="D"/><junction id="E"/>
          <edge id="in" from="B" to="A"><lane length="1"/></edge>
          <edge id="out" from="A" to="C">
            <lane length="1"/><lane length="1" allow="pedestrian"/>
          </edge>
          <edge id="wrong_direction" from="D" to="A"><lane length="1"/></edge>
          <edge id="walk" from="A" to="E"><lane length="1" disallow="passenger"/></edge>
          <edge id=":A" function="internal"><lane length="1"/></edge>
          <tlLogic id="x">{phases}</tlLogic>
          <connection from="in" to="{target}" fromLane="0" toLane="{lane}"
                      tl="{controller}" linkIndex="{index}"/>
        </net>
    """, encoding="utf-8")
    report = analyze_net(path)
    assert report["nodes_by_degree"] == {"1": 3, "3": 1}
    assert report["signal_nodes"] == report["junction_candidates"] == 1
    assert report["signal_candidates"] == 0
    assert report["signal_junctions"] == {}


def test_unsignaled_loop_does_not_count_itself_as_neighbour(sumo_dir: Path) -> None:
    path = sumo_dir / "loop.net.xml"
    path.write_text(
        '<net><junction id="A" type="priority"/>'
        '<edge id="loop" from="A" to="A"><lane length="1"/></edge></net>',
        encoding="utf-8",
    )
    result = analyze_net(path)
    assert result["nodes_by_degree"] == {"0": 1}
    assert result["signal_node_ids"] == []
    assert result["signal_candidates"] == result["controllers"] == 0


@pytest.mark.parametrize(("analyze", "xml"), [
    (analyze_osm, "<net/>"),
    (analyze_osm, "<osm/>"),
    (analyze_net, "<osm/>"),
    (analyze_net, "<net/>"),
    (analyze_net, '<net><edge id="1" from="A" to="B"><lane length="2"/></edge></net>'),
    (analyze_net, '<net><junction id="A"/><junction id="B"/>'
                  '<edge id="1" from="A" to="B"><lane/></edge></net>'),
    (analyze_net, '<net><junction id="A"/><junction id="B"/>'
                  '<edge id="1" from="A" to="B"><lane length="NaN"/></edge></net>'),
])
def test_reject_incomplete_input(sumo_dir: Path, analyze, xml: str) -> None:
    path = sumo_dir / "bad.xml"
    path.write_text(xml, encoding="utf-8")
    with pytest.raises(ValueError):
        analyze(path)
