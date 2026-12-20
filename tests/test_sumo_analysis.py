"""Kavramsal XML örnekleriyle OSM ve SUMO ölçüm kurallarını sınar."""

from pathlib import Path

import pytest

from simulator.sumo.analysis import analyze_net, analyze_osm


def test_osm_counts_highways_and_signal_nodes_separately(tmp_path: Path) -> None:
    path = tmp_path / "tags.osm"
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


def test_net_counts_distinct_neighbours_and_weak_components(tmp_path: Path) -> None:
    path = tmp_path / "graph.net.xml"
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
          <tlLogic id="x" programID="1"/>
          <tlLogic id="x" programID="2"/>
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
    assert result["controllers"] == 1
    assert result["controller_ids"] == ["x"]
    assert result["weak_components"] == 2
    assert result["largest_component_nodes"] == 4


def test_unsignaled_loop_does_not_count_itself_as_neighbour(tmp_path: Path) -> None:
    path = tmp_path / "loop.net.xml"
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
def test_reject_incomplete_input(tmp_path: Path, analyze, xml: str) -> None:
    path = tmp_path / "bad.xml"
    path.write_text(xml, encoding="utf-8")
    with pytest.raises(ValueError):
        analyze(path)
