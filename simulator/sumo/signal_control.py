"""Kuyruğa göre kural tabanlı ışık kontrolü (ADR-0008)."""

from dataclasses import dataclass

MIN_GREEN_S = 10
MAX_GREEN_S = 60
LOOKBACK_M = 100
# Yeşil fazı program bitirmesin; ne zaman biteceğine kural karar verir.
HOLD_S = 3600


def should_switch(green_for_s: int, green_queue: int, red_queue: int) -> bool:
    """Yeşil faz şimdi bitmeli mi?"""
    if green_for_s < MIN_GREEN_S or red_queue == 0:
        return False
    return red_queue > green_queue or green_for_s >= MAX_GREEN_S


def is_green_phase(state: str) -> bool:
    return "y" not in state.lower() and "g" in state.lower()


def upstream_edges(net, edge, lookback_m: float = LOOKBACK_M) -> set[str]:
    """Durma çizgisinden geriye kuyruk sayılacak parçalar. Başka bir ışıkta durur."""
    found, pending = {edge.getID()}, [(edge, edge.getLength())]
    while pending:
        current, covered = pending.pop()
        node = current.getFromNode()
        if covered >= lookback_m or node.getType().startswith("traffic_light"):
            continue
        for previous in current.getIncoming():
            if previous.getFunction() != "internal" and previous.getID() not in found:
                found.add(previous.getID())
                pending.append((previous, covered + previous.getLength()))
    return found


@dataclass
class _Light:
    states: list[str]
    links: list[set[str]]  # bağlantı sırasına göre kuyruk parçaları
    phase: int = -1
    since: int = 0


class QueueController:
    """Verilen ışıkları her simülasyon adımından sonra yönetir."""

    def __init__(self, connection, net, light_ids: list[str]):
        self._connection = connection
        self._lights = {}
        for light_id in light_ids:
            logic = connection.trafficlight.getAllProgramLogics(light_id)[0]
            links = []
            for group in connection.trafficlight.getControlledLinks(light_id):
                edges = set()
                for incoming, _, _ in group:
                    edges |= upstream_edges(net, net.getLane(incoming).getEdge())
                links.append(edges)
            self._lights[light_id] = _Light([p.state for p in logic.phases], links)

    def _queue(self, light: _Light, indices: list[int]) -> int:
        edges = set().union(*(light.links[i] for i in indices))
        return sum(self._connection.edge.getLastStepHaltingNumber(edge) for edge in edges)

    def _decide(self, light_id: str, now_s: int, green_for_s: int, green_queue: int, red_queue: int) -> bool:
        return should_switch(green_for_s, green_queue, red_queue)

    def step(self, now_s: int) -> None:
        api = self._connection.trafficlight
        for light_id, light in self._lights.items():
            phase = api.getPhase(light_id)
            state = light.states[phase]
            if phase != light.phase:
                light.phase, light.since = phase, now_s
                if is_green_phase(state):
                    api.setPhaseDuration(light_id, HOLD_S)
            if not is_green_phase(state):
                continue
            green = [i for i, value in enumerate(state) if value in "Gg"]
            red = [i for i, value in enumerate(state) if value == "r"]
            if self._decide(light_id, now_s, now_s - light.since,
                            self._queue(light, green), self._queue(light, red)):
                api.setPhase(light_id, (phase + 1) % len(light.states))
