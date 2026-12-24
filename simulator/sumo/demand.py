"""Tohumlu binek aracı talebini SUMO rota dosyasına dönüştürür."""

from collections import deque
from itertools import pairwise
from math import dist
from pathlib import Path
from random import Random
from xml.etree import ElementTree as ET

from .scenario import Scenario

VEHICLE_CLASS = "passenger"
MAX_DESTINATIONS = 64
ARTERIAL_TYPES = ("highway.trunk", "highway.primary", "highway.secondary", "highway.tertiary")
MAX_ATTEMPTS = 500


def _destinations(outgoing, origin):
    """Kopuk ağlarda da yalnızca erişilebilir yerel hedeflerden seçim yap."""
    pending = deque([origin])
    seen = {origin}
    candidates = []
    while pending:
        for edge in outgoing[pending.popleft()]:
            if edge in seen:
                continue
            seen.add(edge)
            pending.append(edge)
            candidates.append(edge)
            if len(candidates) == MAX_DESTINATIONS:
                return candidates
    return candidates


def _arterial_trip(net, rng, starts, ends, min_trip_m):
    """Ana yollar arasında yeterince uzak ve sürülebilir bir yolculuk seçer (ADR-0008)."""
    for _ in range(MAX_ATTEMPTS):
        origin, destination = rng.choice(starts), rng.choice(ends)
        if dist(origin.getFromNode().getCoord(), destination.getToNode().getCoord()) < min_trip_m:
            continue
        path, _ = net.getShortestPath(origin, destination, vClass=VEHICLE_CLASS)
        if path:
            return origin, destination, path
    raise ValueError(f"Ana yollarda en az {min_trip_m} m uzunluğunda bağlantılı yolculuk bulunamadı.")


def generate_routes(net, scenario: Scenario, output: Path) -> tuple[str, ...]:
    """Kalkış sırasıyla rotaları yazar ve izlenecek parça kimliklerini döndürür."""
    edges = {edge for edge in net.getEdges(withInternal=False) if edge.allows(VEHICLE_CLASS)}
    # Bağlantı izni hem şerit izinlerini hem de dönüş kısıtlarını kapsar.
    outgoing = {
        edge: sorted(
            (other for other in edge.getAllowedOutgoing(VEHICLE_CLASS) if other in edges and other != edge),
            key=lambda other: other.getID(),
        )
        for edge in edges
    }
    origins = sorted((edge for edge in edges if outgoing[edge]), key=lambda edge: edge.getID())
    if not origins:
        raise ValueError("Ağda iki farklı parçayı bağlayan passenger sınıfına açık yol yok.")

    rng = Random(scenario.run.seed)
    routes = ET.Element("routes")
    # SUMO'da güvenli takip süresi sürücünün tepki adımından kısa olmamalı.
    ET.SubElement(routes, "vType", id="car", vClass=VEHICLE_CLASS, tau=str(scenario.run.step_seconds))
    # Varış parçasının çıkışı olması gerekmez.
    starts = [edge for edge in origins if edge.getType().startswith(ARTERIAL_TYPES)]
    ends = sorted((edge for edge in edges if edge.getType().startswith(ARTERIAL_TYPES)), key=lambda e: e.getID())
    if scenario.demand.pattern == "arterial" and not starts:
        raise ValueError("Ağda ana yol (trunk, primary, secondary, tertiary) yok.")
    monitored = set()
    for index in range(scenario.demand.count):
        if scenario.demand.pattern == "arterial":
            origin, destination, path = _arterial_trip(net, rng, starts, ends, scenario.demand.min_trip_m)
        else:
            origin = rng.choice(origins)
            destination = rng.choice(_destinations(outgoing, origin))
            path, _ = net.getShortestPath(origin, destination, vClass=VEHICLE_CLASS)
        if (not path or path[0] != origin or path[-1] != destination
                or any(b not in outgoing.get(a, ()) for a, b in pairwise(path))):
            raise RuntimeError(f"Geçersiz SUMO rotası: {origin.getID()} -> {destination.getID()}")
        ids = [edge.getID() for edge in path]
        monitored.update(ids)
        vehicle = ET.SubElement(
            routes, "vehicle", id=f"veh_{index}", type="car",
            depart=str(index * scenario.demand.interval_seconds), departLane="best",
        )
        ET.SubElement(vehicle, "route", edges=" ".join(ids))

    ET.indent(routes)
    ET.ElementTree(routes).write(output, encoding="utf-8", xml_declaration=True)
    return tuple(sorted(monitored))
