"""OSM süzgecini coğrafi ağ üretmeden küçük XML parçalarıyla sına."""

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from simulator.sumo.roads import prepare_roads


def test_service_access_and_restriction_members(sumo_dir: Path) -> None:
    source = ET.fromstring("""
        <osm>
          <node id="a"/><node id="b"/><node id="unused"/>
          <way id="s"><nd ref="a"/><tag k="highway" v="service"/></way>
          <way id="r"><nd ref="a"/><nd ref="b"/><tag k="highway" v="residential"/></way>
          <way id="other"><nd ref="unused"/><tag k="railway" v="rail"/></way>
          <relation id="t">
            <member type="way" ref="s" role="from"/><member type="node" ref="a" role="via"/>
            <member type="way" ref="r" role="to"/><tag k="type" v="restriction"/>
            <tag k="restriction" v="no_left_turn"/>
          </relation>
          <relation id="partial">
            <member type="way" ref="other"/><tag k="type" v="restriction"/>
          </relation>
          <relation id="bus"><tag k="type" v="route"/></relation>
        </osm>""")
    options, splits = prepare_roads(source, sumo_dir, (0, 0, 1, 1))
    assert splits == {}
    assert options == ["--type-files", "${SUMO_HOME}/data/typemap/osmNetconvert.typ.xml,service.typ.xml"]
    service = ET.parse(sumo_dir / "service.typ.xml").find("type[@id='highway.service']")
    assert "passenger" in service.get("allow").split()
    roads = ET.parse(sumo_dir / "roads.osm")
    assert [way.get("id") for way in roads.findall("way")] == ["s", "r"]
    assert [node.get("id") for node in roads.findall("node")] == ["a", "b"]
    assert [rel.get("id") for rel in roads.findall("relation")] == ["t"]
    assert roads.find("relation/tag[@k='restriction']").get("v") == "no_left_turn"


@pytest.mark.parametrize("key,value", [
    ("access", "private"), ("vehicle", "no"), ("motor_vehicle", "customers"),
    ("motorcar", "no"), ("motorcar:conditional", "no @ (Mo-Fr)"),
    ("service", "driveway"), ("service", "parking_aisle"),
])
def test_no_general_access_for_restricted_service(sumo_dir: Path, key: str, value: str) -> None:
    root = ET.fromstring('<osm><way id="s"><tag k="highway" v="service"/></way></osm>')
    ET.SubElement(root.find("way"), "tag", k=key, v=value)
    assert prepare_roads(root, sumo_dir, (0, 0, 1, 1)) == ([], {})
    assert ET.parse(sumo_dir / "roads.osm").find("way") is None


def test_blocked_nodes_and_signal_bounds_preserve_source(sumo_dir: Path) -> None:
    root = ET.fromstring("""
        <osm>
          <node id="gate"><tag k="access" v="no"/><tag k="barrier" v="gate"/></node>
          <node id="block"><tag k="motor_vehicle" v="no"/><tag k="barrier" v="block"/></node>
          <node id="inside" lon="1" lat="0"><tag k="highway" v="traffic_signals"/></node>
          <node id="outside" lon="2" lat="0"><tag k="highway" v="traffic_signals"/></node>
          <way id="a"><nd ref="gate"/><tag k="highway" v="tertiary"/></way>
          <way id="b"><nd ref="block"/><tag k="highway" v="tertiary"/></way>
          <way id="c"><nd ref="inside"/><nd ref="outside"/><tag k="highway" v="primary"/></way>
        </osm>""")
    before = ET.tostring(root)
    prepare_roads(root, sumo_dir, (0, 0, 1, 1))
    assert ET.tostring(root) == before
    roads = ET.parse(sumo_dir / "roads.osm")
    assert [way.get("id") for way in roads.findall("way")] == ["c"]
    assert roads.find("node[@id='inside']/tag").get("v") == "traffic_signals"
    assert roads.find("node[@id='outside']").get("lon") == "2"
    assert roads.find("node[@id='outside']/tag") is None


@pytest.mark.parametrize("restricted", [False, True])
def test_parallel_routes_keep_geometry_and_restrictions(sumo_dir: Path, restricted: bool) -> None:
    root = ET.fromstring("""
        <osm>
          <way id="1"><nd ref="A"/><nd ref="B"/><tag k="highway" v="residential"/></way>
          <way id="2"><nd ref="B"/><nd ref="M"/><nd ref="A"/>
            <tag k="highway" v="residential"/><tag k="name" v="Test"/>
          </way>
        </osm>""")
    if restricted:
        root.append(ET.fromstring("""
            <relation><member type="way" ref="2" role="from"/>
              <tag k="type" v="restriction"/>
            </relation>"""))
    before = ET.tostring(root)
    _, splits = prepare_roads(root, sumo_dir, (0, 0, 1, 1))
    assert ET.tostring(root) == before
    ways = ET.parse(sumo_dir / "roads.osm").findall("way")
    if restricted:
        assert not splits and len(ways) == 2
    else:
        assert splits == {"3": {"way": "2", "via": "M"}}
        assert [[n.get("ref") for n in w.findall("nd")] for w in ways] == [
            ["A", "B"], ["B", "M"], ["M", "A"],
        ]
        assert all(w.find("tag[@v='Test']") is not None for w in ways[1:])
