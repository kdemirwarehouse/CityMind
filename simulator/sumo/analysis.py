"""OSM dökümünü ve SUMO otomobil ağını ADR-0002 ve ADR-0003 ölçütleriyle özetler."""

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


def _allows_passenger(lane: ET.Element) -> bool:
    allowed = lane.get("allow", "all").split()
    denied = lane.get("disallow", "").split()
    classes = {"passenger", "all"}
    return not classes.isdisjoint(allowed) and classes.isdisjoint(denied)


def _signal_junctions(
    root: ET.Element,
    candidates: set[str],
    neighbors: dict[str, set[str]],
    edges: dict[str, tuple[str, str, set[str]]],
) -> dict:
    """Denetleyici birden çok düğümü yönetebilir. Kavşağı yol uçlarından bulur."""
    # Aynı denetleyicinin tüm program ve fazlarında erişilebilen sütunlar.
    widths = {}
    for logic in root.iterfind("tlLogic"):
        controller = logic.attrib["id"]
        width = min((len(p.get("state", "")) for p in logic.iterfind("phase")), default=0)
        widths[controller] = min(widths.get(controller, width), width)

    movements = defaultdict(set)
    controllers = defaultdict(set)
    for link in root.iterfind("connection[@tl]"):
        controller = link.attrib["tl"]
        try:
            index = int(link.get("linkIndex", "-1"))
        except ValueError:
            continue
        if not 0 <= index < widths.get(controller, 0):
            continue
        source, target = link.get("from"), link.get("to")
        if source not in edges or target not in edges:
            continue
        _, node, incoming = edges[source]
        start, _, outgoing = edges[target]
        if node != start or node not in candidates:
            continue
        first, last = link.get("fromLane"), link.get("toLane")
        if first not in incoming or last not in outgoing:
            continue
        movements[node].add((source, first, target, last))
        controllers[node].add(controller)

    return {
        node: {
            "neighbors": sorted(neighbors[node]),
            "controlled_connections": len(movements[node]),
            "controller_ids": sorted(controllers[node]),
        }
        for node in sorted(movements)
    }


def analyze_net(path: Path) -> dict:
    """Yol uçlarını tekilleştirir, karşı yönleri uzunlukta ayrı sayar."""
    root = _read_xml(path, "net")
    junctions = {j.attrib["id"]: j.get("type") for j in root.iterfind("junction")}
    neighbors = defaultdict(set)
    edges = {}
    types = Counter()
    lengths = []
    for edge in root.iterfind("edge"):
        if edge.get("function", "normal") != "normal" or edge.get("id", "").startswith(":"):
            continue
        source, target = edge.get("from"), edge.get("to")
        if source not in junctions or target not in junctions:
            raise ValueError(f"Tanımsız yol ucu: {edge.get('id')}")
        # Şerit sayısıyla çarpmamak için yalnızca ilk otomobil şeridini ölç.
        all_lanes = edge.findall("lane")
        if not all_lanes:
            raise ValueError(f"Şerit eksik: {edge.get('id')}")
        lanes = {
            item.get("index", str(i)): item
            for i, item in enumerate(all_lanes) if _allows_passenger(item)
        }
        if not lanes:
            continue
        edges[edge.attrib["id"]] = (source, target, set(lanes))
        lane = next(iter(lanes.values()))
        if not lane.get("length"):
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
    signal_junctions = _signal_junctions(root, signals & candidates, neighbors, edges)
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
        "signal_candidates": len(signal_junctions),
        "signal_candidate_ids": sorted(signal_junctions),
        "signal_junctions": signal_junctions,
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
