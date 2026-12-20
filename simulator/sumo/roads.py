"""Ham OSM kesitinden otomobil ağı için ayrı bir netconvert girdisi üretir."""

from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

from .adapter import BoundingBox


def _tags(element: ET.Element) -> dict[str, str]:
    return {tag.attrib["k"]: tag.attrib["v"] for tag in element.findall("tag")}


def _restricted(tags: dict[str, str]) -> bool:
    # Koşullu veya yön bazlı izinleri bütün yola yaymamak için kapsam dışında tut.
    for key, value in tags.items():
        if key.split(":")[0] in {"access", "vehicle", "motor_vehicle", "motorcar"}:
            if ":" in key or value not in {"yes", "permissive", "designated"}:
                return True
    return tags.get("barrier") not in (None, "no") and tags.get("motorcar") != "yes"


def _road_node(node: ET.Element, bbox: BoundingBox) -> ET.Element:
    """Dışarı taşan yolun geometrisini tut, pilot dışındaki ışıkları modelleme."""
    west, south, east, north = bbox
    result = ET.Element("node", node.attrib)
    for tag in node.findall("tag"):
        key, value = tag.attrib["k"], tag.attrib["v"]
        if key == "public_transport" or (key, value) == ("highway", "bus_stop"):
            continue
        if key.startswith("traffic_signals") or value == "traffic_signals":
            if not (west <= float(node.attrib["lon"]) <= east and
                    south <= float(node.attrib["lat"]) <= north):
                continue
        result.append(tag)
    return result


def split_parallel_roads(roads: ET.Element) -> dict[str, dict[str, str]]:
    """Aynı iki ucu paylaşan kollardan birinin mevcut ara düğümünü korur.

    SUMO, iki farklı güzergâhı aynı başlangıç ve bitiş düğümlerine
    indirgerse ters yönü belirsiz bulabilir. Yalnızca ara dosyada böl,
    hiçbir koordinat ekleme ve dönüş kısıtı olan yolları değiştirme.
    """
    ways = roads.findall("way")
    frequency = Counter(nd.attrib["ref"] for way in ways for nd in way.findall("nd"))
    protected = {m.attrib["ref"] for m in roads.findall("relation/member[@type='way']")}
    segments = defaultdict(list)
    for way in ways:
        tags = _tags(way)
        if tags.get("highway") not in {"residential", "service"} or tags.get("oneway", "no") != "no":
            continue
        refs = [nd.attrib["ref"] for nd in way.findall("nd")]
        if len(refs) < 2 or refs[0] == refs[-1] or "junction" in tags:
            continue
        start = 0
        for end in range(1, len(refs)):
            if frequency[refs[end]] > 1 or end == len(refs) - 1:
                if refs[start] != refs[end]:
                    pair = tuple(sorted((refs[start], refs[end])))
                    segments[pair].append((way, start, end))
                start = end

    changes = {}
    next_id = max((int(w.attrib["id"]) for w in ways if w.attrib["id"].isdigit()), default=0)
    for paths in segments.values():
        if len(paths) != 2 or any(w.attrib["id"] in protected for w, _, _ in paths):
            continue
        way, start, end = max(paths, key=lambda path: path[2] - path[1])
        if end - start < 2 or paths[0][0] is paths[1][0]:
            continue
        nodes = way.findall("nd")
        mid = (start + end) // 2
        next_id += 1
        # Yerel kimliklerin OSM ile eşlemesi manifestte saklanır.
        original = way.attrib["id"]
        changes[str(next_id)] = {"way": original, "via": nodes[mid].attrib["ref"]}
        protected.add(original)
        index = list(roads).index(way)
        roads.remove(way)
        for offset, (key, section) in enumerate(((original, nodes[:mid + 1]), (str(next_id), nodes[mid:]))):
            part = ET.Element("way", id=key)
            part.extend(section)
            part.extend(way.findall("tag"))
            roads.insert(index + offset, part)
    return changes


def prepare_roads(root: ET.Element, directory: Path, bbox: BoundingBox) -> tuple[list[str], dict]:
    """Kaynağı değiştirmeden roads.osm yazar ve ek netconvert seçeneklerini döndürür."""
    blocked = {node.get("id") for node in root.iter("node") if _restricted(_tags(node))}
    ways = {}
    has_service = False
    node_ids = set()
    for way in root.iter("way"):
        tags = _tags(way)
        if not tags.get("highway") or tags.get("area") == "yes" or _restricted(tags):
            continue
        refs = {nd.get("ref") for nd in way.findall("nd")}
        if refs & blocked:
            continue
        if tags["highway"] == "service":
            # Otopark içi koridorlar ve özel girişler genel dolaşıma katılmaz.
            if "service" in tags:
                continue
            has_service = True
        ways[way.attrib["id"]] = way
        node_ids.update(refs)

    roads = ET.Element("osm", root.attrib)
    roads.extend(root.findall("bounds"))
    roads.extend(_road_node(node, bbox) for node in root.iter("node") if node.get("id") in node_ids)
    roads.extend(ways.values())
    retained = {"node": node_ids, "way": ways}
    for relation in root.iter("relation"):
        if _tags(relation).get("type") != "restriction":
            continue
        if all(member.get("ref") in retained.get(member.get("type"), ())
               for member in relation.findall("member")):
            roads.append(relation)
    splits = split_parallel_roads(roads)
    ET.ElementTree(roads).write(directory / "roads.osm", encoding="utf-8", xml_declaration=True)
    if not has_service:
        return [], splits
    # SUMO 1.29'un hizmet yolu sınıfına sadece passenger ekle. Diğer tipler
    # kurulu SUMO sürümünden gelir. Değişkeni netconvert kendisi genişletir.
    (directory / "service.typ.xml").write_text(
        '<types><type id="highway.service" numLanes="1" speed="5.56" priority="1" '
        'oneway="false" allow="passenger delivery pedestrian bicycle"/></types>\n',
        encoding="utf-8",
    )
    return ["--type-files", "${SUMO_HOME}/data/typemap/osmNetconvert.typ.xml,service.typ.xml"], splits
