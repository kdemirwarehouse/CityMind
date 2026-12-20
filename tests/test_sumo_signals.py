"""Yaklaşım sinyallerini eşleme kurallarını küçük XML parçalarıyla sınar."""

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from simulator.sumo.signals import signal_joins, write_joins


BBOX = (0, 0, 1, 1)


@pytest.fixture
def approach() -> ET.Element:
    # S sinyali ile J kavşağı arasındaki mesafe yaklaşık 11 metredir.
    return ET.fromstring("""
        <osm>
          <node id="S" lon="0" lat="0"><tag k="highway" v="traffic_signals"/></node>
          <node id="J" lon="0.0001" lat="0"/>
          <way>
            <nd ref="A"/><nd ref="S"/><nd ref="J"/>
            <tag k="highway" v="trunk_link"/><tag k="oneway" v="yes"/>
          </way>
          <way><nd ref="B"/><nd ref="J"/><nd ref="C"/><tag k="highway" v="primary"/></way>
        </osm>
    """)


def test_join_xml_uses_verified_pair(approach: ET.Element, sumo_dir: Path) -> None:
    joins = signal_joins(approach, BBOX)
    assert joins == {"S": "J"}
    path = sumo_dir / "joins.nod.xml"
    write_joins(path, joins)
    nodes = ET.parse(path).getroot()
    assert nodes.tag == "nodes"
    assert [item.attrib for item in nodes.findall("join")] == [{"id": "signal_S", "nodes": "S J"}]


@pytest.mark.parametrize(("node", "lon"), [("S", "-0.0001"), ("J", "-0.0001"), ("J", "0.0004")])
def test_skip_out_of_bounds_or_distant_pair(approach: ET.Element, node: str, lon: str) -> None:
    approach.find(f"node[@id='{node}']").set("lon", lon)
    assert signal_joins(approach, BBOX) == {}


@pytest.mark.parametrize("node", ["S", "J"])
def test_crossing_is_not_merged(approach: ET.Element, node: str) -> None:
    ET.SubElement(approach.find(f"node[@id='{node}']"), "tag", k="crossing", v="traffic_signals")
    assert signal_joins(approach, BBOX) == {}


def test_footway_cannot_create_junction(approach: ET.Element) -> None:
    approach.find("way/tag[@v='primary']").set("v", "footway")
    assert signal_joins(approach, BBOX) == {}


def test_reverse_oneway_uses_driving_direction(approach: ET.Element) -> None:
    way = approach.find("way")
    way.find("tag[@k='oneway']").set("v", "-1")
    assert signal_joins(approach, BBOX) == {}
    way[:3] = reversed(way.findall("nd"))
    assert signal_joins(approach, BBOX) == {"S": "J"}


def test_two_way_is_ambiguous(approach: ET.Element) -> None:
    approach.find("way/tag[@k='oneway']").set("v", "no")
    assert signal_joins(approach, BBOX) == {}


def test_competing_signals_are_not_combined(approach: ET.Element) -> None:
    approach.append(ET.fromstring("""
        <node id="T" lon="0.0002" lat="0"><tag k="highway" v="traffic_signals"/></node>
    """))
    approach.append(ET.fromstring("""
        <way><nd ref="D"/><nd ref="T"/><nd ref="J"/>
          <tag k="highway" v="primary"/><tag k="oneway" v="yes"/>
        </way>
    """))
    assert signal_joins(approach, BBOX) == {}
