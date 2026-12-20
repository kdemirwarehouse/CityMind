"""Tek yönlü OSM yaklaşımlarında ışığı doğrudan bağlı olduğu kavşağa taşır."""

import math
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

from .adapter import BoundingBox

# Pilotun en uzun işaretli son yaklaşımı yaklaşık 33,5 m.
MAX_APPROACH_M = 35
ROAD_TYPES = {
    "motorway", "trunk", "primary", "secondary", "tertiary",
    "residential", "unclassified", "living_street", "service",
}


def _distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Kısa mesafelerde WGS84 boylam farkını ortalama enlemle ölçekler."""
    lon, lat = a
    x = (b[0] - lon) * math.cos(math.radians((lat + b[1]) / 2))
    return math.radians(math.hypot(x, b[1] - lat)) * 6_371_000


def signal_joins(root: ET.Element, bbox: BoundingBox) -> dict[str, str]:
    """Sinyal kimliğini sıradaki OSM kavşak kimliğine eşler."""
    west, south, east, north = bbox
    points = {}
    signals = set()
    excluded = set()
    for node in root.iterfind("node"):
        node_id = node.attrib["id"]
        lon, lat = float(node.attrib["lon"]), float(node.attrib["lat"])
        if not (west <= lon <= east and south <= lat <= north):
            continue
        points[node_id] = (lon, lat)
        tags = {tag.attrib["k"]: tag.attrib["v"] for tag in node.findall("tag")}
        if tags.get("highway") == "traffic_signals":
            signals.add(node_id)
        if tags.get("highway") == "crossing" or "crossing" in tags or "crossing:signals" in tags:
            excluded.add(node_id)

    neighbors = defaultdict(set)
    approaches = defaultdict(list)
    for way in root.iterfind("way"):
        tags = {tag.attrib["k"]: tag.attrib["v"] for tag in way.findall("tag")}
        if tags.get("highway", "").removesuffix("_link") not in ROAD_TYPES:
            continue
        refs = [nd.attrib["ref"] for nd in way.findall("nd")]
        if tags.get("oneway") == "-1":
            refs.reverse()
        for a, b in zip(refs, refs[1:]):
            if a != b:
                neighbors[a].add(b)
                neighbors[b].add(a)
        if tags.get("oneway") in {"yes", "1", "true", "-1"}:
            for source, target in zip(refs[1:], refs[2:]):
                if source in signals:
                    approaches[source].append(target)

    # Birbirine yakın paralel yolları veya iki farklı sinyali birleştirme.
    groups = defaultdict(list)
    for source, targets in approaches.items():
        if len(targets) != 1 or len(neighbors[source]) != 2 or source in excluded:
            continue
        target = targets[0]
        if target not in points or target in excluded or target in signals:
            continue
        if len(neighbors[target]) >= 3 and _distance(points[source], points[target]) <= MAX_APPROACH_M:
            groups[target].append(source)
    return {ids[0]: target for target, ids in sorted(groups.items()) if len(ids) == 1}


def write_joins(path: Path, joins: dict[str, str]) -> None:
    """SUMO'ya yalnızca doğrulanan düğüm çiftlerini verir."""
    nodes = ET.Element("nodes")
    for source, target in joins.items():
        ET.SubElement(nodes, "join", id=f"signal_{source}", nodes=f"{source} {target}")
    ET.indent(nodes)
    ET.ElementTree(nodes).write(path, encoding="utf-8", xml_declaration=True)
