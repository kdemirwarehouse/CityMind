"""OSM dökümünü ve SUMO otomobil ağını ADR-0002 ölçütleriyle özetler."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET


def _read_xml(path: Path, tag: str) -> ET.Element:
    root = ET.parse(path).getroot()
    if root.tag != tag:
        raise ValueError(f"{path} için <{tag}> kökü bekleniyor.")
    return root


def analyze_osm(path: Path) -> dict:
    """Filtreleme öncesi tüm highway yollarını ve sinyal düğümlerini sayar."""
    root = _read_xml(path, "osm")
    ways = Counter(
        tag.get("v") for tag in root.iterfind("way/tag[@k='highway']") if tag.get("v")
    )
    if not ways:
        raise ValueError("OSM dökümünde highway etiketli yol yok.")
    signals = root.findall("node/tag[@k='highway'][@v='traffic_signals']/..")
    crossings = root.findall("node/tag[@k='crossing'][@v='traffic_signals']/..")
    report = {
        "highway_ways": ways.total(),
        "ways_by_highway": dict(ways),
        "signal_nodes": len(signals),
        "signal_node_ids": sorted(node.attrib["id"] for node in signals),
        "signal_crossing_ids": sorted(node.attrib["id"] for node in crossings),
    }
    # OSM API, sınırı geçen yolların dışarıdaki düğümlerini de döndürür.
    bounds = root.find("bounds")
    if bounds is not None:
        west, south, east, north = (
            float(bounds.attrib[key]) for key in ("minlon", "minlat", "maxlon", "maxlat")
        )
        report["in_bounds_signal_node_ids"] = sorted(
            node.attrib["id"] for node in signals
            if west <= float(node.attrib["lon"]) <= east and south <= float(node.attrib["lat"]) <= north
        )
    return report


def _component_sizes(neighbors: dict[str, set[str]]) -> list[int]:
    """Yönleri yok sayarak her bağlı bileşeni bir kez dolaşır."""
    unseen = set(neighbors)
    sizes = []
    while unseen:
        stack = [unseen.pop()]
        size = 0
        while stack:
            node = stack.pop()
            size += 1
            for other in neighbors[node]:
                if other in unseen:
                    unseen.remove(other)
                    stack.append(other)
        sizes.append(size)
    return sizes


def analyze_net(path: Path) -> dict:
    """Yol uçlarını tekilleştirir, karşı yönleri uzunlukta ayrı sayar."""
    root = _read_xml(path, "net")
    junctions = {j.attrib["id"]: j.get("type") for j in root.iterfind("junction")}
    neighbors = defaultdict(set)
    types = Counter()
    lengths = []
    for edge in root.iterfind("edge"):
        if edge.get("function", "normal") != "normal" or edge.get("id", "").startswith(":"):
            continue
        source, target = edge.get("from"), edge.get("to")
        if source not in junctions or target not in junctions:
            raise ValueError(f"Tanımsız yol ucu: {edge.get('id')}")
        # Şerit sayısıyla çarpmamak için yalnızca ilk şeridi ölç.
        lane = edge.find("lane")
        if lane is None or not lane.get("length"):
            raise ValueError(f"Şerit uzunluğu eksik: {edge.get('id')}")
        length = float(lane.attrib["length"])
        if not math.isfinite(length) or length <= 0:
            raise ValueError(f"Geçersiz şerit uzunluğu: {edge.get('id')}")
        lengths.append(length)
        types[edge.get("type", "unknown")] += 1
        neighbors[source].add(target)
        neighbors[target].add(source)
    if not lengths:
        raise ValueError("SUMO ağında normal yol parçası yok.")

    for node, adjacent in neighbors.items():
        adjacent.discard(node)
    degrees = Counter(str(len(adjacent)) for adjacent in neighbors.values())
    candidates = {node for node in neighbors if len(neighbors[node]) >= 3}
    signals = {
        node for node in neighbors
        if junctions[node] in {"traffic_light", "traffic_light_unregulated", "traffic_light_right_on_red"}
    }
    controllers = {logic.attrib["id"] for logic in root.iterfind("tlLogic")}
    sizes = _component_sizes(neighbors)
    return {
        "directed_edges": types.total(),
        "edges_by_type": dict(types),
        "directed_length_m": round(math.fsum(lengths), 2),
        "nodes": len(neighbors),
        "nodes_by_degree": dict(degrees),
        "junction_candidates": len(candidates),
        "signal_nodes": len(signals),
        "signal_node_ids": sorted(signals),
        "signal_candidates": len(signals & candidates),
        "signal_candidate_ids": sorted(signals & candidates),
        "controllers": len(controllers),
        "controller_ids": sorted(controllers),
        "weak_components": len(sizes),
        "largest_component_nodes": max(sizes),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osm", required=True, type=Path, help="Kaynak OSM XML dosyası")
    parser.add_argument("--net", required=True, type=Path, help="Dönüştürülen SUMO ağı")
    args = parser.parse_args()
    try:
        report = {"osm": analyze_osm(args.osm), "sumo": analyze_net(args.net)}
    except (OSError, ET.ParseError, ValueError, KeyError) as error:
        parser.error(f"Ağ analizi başarısız: {error}")
    print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
