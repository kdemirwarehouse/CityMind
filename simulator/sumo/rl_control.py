"""Tablo tabanlı Q-öğrenme ile ışık kontrolü (ADR-0009)."""

import random

from .signal_control import MAX_GREEN_S, MIN_GREEN_S, QueueController, should_switch

ALPHA = 0.1
GAMMA = 0.95
DECISION_S = 5
KEEP, SWITCH = 0, 1


def state_key(green_for_s: int, green_queue: int, red_queue: int) -> str:
    def bucket(queue):
        return sum(queue > limit for limit in (0, 2, 5, 10))

    elapsed = sum(green_for_s >= limit for limit in (20, 40))
    return f"{bucket(green_queue)},{bucket(red_queue)},{elapsed}"


def update(table: dict, visits: dict, transitions) -> None:
    """Geçiş: (durum, eylem, ödül, sonraki durum, geçen saniye)."""
    for state, action, reward, following, elapsed_s in transitions:
        values = table.setdefault(state, [0.0, 0.0])
        visits.setdefault(state, [0, 0])[action] += 1
        best = max(table.get(following, (0.0, 0.0)))
        target = reward + GAMMA ** (elapsed_s / DECISION_S) * best
        values[action] += ALPHA * (target - values[action])


class RLController(QueueController):
    """Kural yöntemiyle aynı güvenlik sınırları içinde sürdür/değiştir seçer."""

    def __init__(self, connection, net, light_ids, table: dict, visits: dict,
                 epsilon: float = 0.0, seed: int = 0):
        super().__init__(connection, net, light_ids)
        self._table, self._visits = table, visits
        self._epsilon, self._rng = epsilon, random.Random(seed)
        self._pending = {}  # ışık -> [durum, eylem, an, kuyruk toplamı, örnek sayısı]
        self.transitions = []

    def _choose(self, state, green_for_s, green_queue, red_queue) -> int:
        if self._epsilon and self._rng.random() < self._epsilon:
            return self._rng.choice((KEEP, SWITCH))
        seen = self._visits.get(state)
        if not seen or not all(seen):
            if self._epsilon:
                return min((KEEP, SWITCH), key=lambda a: seen[a] if seen else 0)
            return int(should_switch(green_for_s, green_queue, red_queue))
        values = self._table[state]
        return int(values[SWITCH] > values[KEEP])

    def _decide(self, light_id, now_s, green_for_s, green_queue, red_queue) -> bool:
        pending = self._pending.get(light_id)
        if pending:
            pending[3] += green_queue + red_queue
            pending[4] += 1
        if green_for_s < MIN_GREEN_S or red_queue == 0:
            return False
        if green_for_s >= MAX_GREEN_S:
            return True
        if (green_for_s - MIN_GREEN_S) % DECISION_S:
            return False
        state = state_key(green_for_s, green_queue, red_queue)
        if pending:
            previous, action, since, total, count = pending
            self.transitions.append((previous, action, -total / count, state, now_s - since))
        action = self._choose(state, green_for_s, green_queue, red_queue)
        self._pending[light_id] = [state, action, now_s, 0, 0]
        return action == SWITCH
