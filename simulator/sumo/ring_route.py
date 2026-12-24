"""Ring duraklarını yol parçalarına yerleştirir ve duraklar arası rotayı çıkarır (ADR-0010)."""

import json
from itertools import pairwise
from pathlib import Path

from .runtime import load_sumo

STOPS_FILE = Path(__file__).with_name("firat-ring-stops.json")
SEARCH_M = 60
STOP_LENGTH_M = 15
# Ağ dönüşümü kampüsün servis yollarını "bus" sınıfına kapatır; ring binek erişimiyle sürülür.
ACCESS_CLASS = "passenger"
# Durak yolun ters tarafındaysa aday yine kalır ama bu kadar metre uzun sayılır.
WRONG_SIDE_PENALTY_M = 400
# Dar yolda U dönüşü uzun araçları birbirine kilitler; ters taraftaki duraktan çok daha pahalı sayılır.
TURNAROUND_PENALTY_M = 3000


def stop_points(network: Path, stops: list[dict]) -> list[tuple[float, float]]:
    """WGS84 durak konumlarını ağın koordinatlarına çevirir."""
    traci, _, binary = load_sumo()
    traci.start([binary, "--net-file", str(network), "--no-step-log", "--no-warnings"], label="ring-geo")
    connection = traci.getConnection("ring-geo")
    try:
        return [connection.simulation.convertGeo(s["lon"], s["lat"], True) for s in stops]
    finally:
        connection.close()


def _candidates(net, point) -> list[tuple]:
    """(parça, parça üzerindeki konum, ceza). Sağ şeritten akan trafikte durak sağdadır."""
    _, sumolib, _ = load_sumo()
    geometry = sumolib.geomhelper
    found = {}
    for lane, distance in sorted(net.getNeighboringLanes(*point, SEARCH_M), key=lambda item: item[1]):
        edge = lane.getEdge()
        if not lane.allows(ACCESS_CLASS) or edge.getID() in found or edge.getFunction() == "internal":
            continue
        shape = lane.getShape()
        offset, _ = geometry.polygonOffsetAndDistanceToPoint(point, shape)
        (ax, ay), (bx, by) = min(pairwise(shape), key=lambda s: geometry.distancePointToLine(point, *s))
        right = (bx - ax) * (point[1] - ay) - (by - ay) * (point[0] - ax) <= 0
        position = offset * edge.getLength() / geometry.polyLength(shape)
        found[edge.getID()] = (edge, position, distance + (0 if right else WRONG_SIDE_PENALTY_M))
    return list(found.values())


def turnarounds(path: list) -> int:
    """Yolda bir parçadan hemen kendi ters yönüne dönülen yer sayısı."""
    return sum(
        a.getFromNode().getID() == b.getToNode().getID() and a.getToNode().getID() == b.getFromNode().getID()
        for a, b in pairwise(path)
    )


def _leg(net, start, end):
    """İki aday arasındaki en kısa sürülebilir yol ve uzunluğu; yoksa None."""
    (first, first_at, _), (second, second_at, _) = start, end
    if first.getID() == second.getID() and second_at > first_at:
        return [first], second_at - first_at
    best = None
    for following in first.getOutgoing():
        path, _ = net.getShortestPath(following, second, vClass=ACCESS_CLASS)
        if path:
            length = sum(e.getLength() for e in path[:-1]) + first.getLength() - first_at + second_at
            if best is None or length < best[1]:
                best = ([first, *path], length)
    return best


def plan_route(network: Path, stops_file: Path = STOPS_FILE) -> dict:
    """Toplam yol ve ters taraf cezası en küçük olan durak yerleşimini seçer."""
    _, sumolib, _ = load_sumo()
    stops = json.loads(stops_file.read_text(encoding="utf-8"))["stops"]
    net = sumolib.net.readNet(str(network), withInternal=False)
    options = [_candidates(net, point) for point in stop_points(network, stops)]
    missing = [s["name"] for s, found in zip(stops, options) if not found]
    if missing:
        raise ValueError(f"Yakınında sürülebilir yol olmayan durak: {', '.join(missing)}")

    costs = [(candidate[2], [candidate], []) for candidate in options[0]]
    for stop, layer in zip(stops[1:], options[1:]):
        following = []
        for candidate in layer:
            choices = []
            for cost, chosen, legs in costs:
                leg = _leg(net, chosen[-1], candidate)
                if leg:
                    # Önceki ayağın son dönüşü de sayılsın diye bir parça geriden bakılır.
                    before = legs[-1][0][-2:-1] if legs else []
                    penalty = TURNAROUND_PENALTY_M * turnarounds([*before, *leg[0]])
                    choices.append((cost + leg[1] + penalty + candidate[2], [*chosen, candidate], [*legs, leg]))
            if choices:
                following.append(min(choices, key=lambda item: item[0]))
        if not following:
            raise ValueError(f"'{stop['name']}' durağına sürülebilir yol yok.")
        costs = following
    _, chosen, legs = min(costs, key=lambda item: item[0])

    route = [chosen[0][0].getID()]
    for path, _ in legs:
        route.extend(edge.getID() for edge in path[1:])
    placed = []
    for index, (stop, (edge, position, _)) in enumerate(zip(stops, chosen)):
        start = max(0.0, min(position - STOP_LENGTH_M / 2, edge.getLength() - STOP_LENGTH_M))
        lane = next(lane for lane in edge.getLanes() if lane.allows(ACCESS_CLASS))
        placed.append({
            "id": f"durak-{index:02d}", "name": stop["name"], "lane": lane.getID(), "edge": edge.getID(),
            "start": round(start, 2), "end": round(min(start + STOP_LENGTH_M, edge.getLength()), 2),
            "point": [round(v, 2) for v in edge.getFromNode().getCoord()],
        })
    used = [net.getEdge(edge) for edge in route]
    return {"route": route, "stops": placed, "turnarounds": turnarounds(used), "length_m": round(sum(length for _, length in legs)),
            "leg_m": [round(length) for _, length in legs]}
