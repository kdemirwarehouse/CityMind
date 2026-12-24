"""Q-öğrenme kararlarının güvenlik sınırları ve güncellemesi (ADR-0009)."""

from simulator.sumo.rl_control import KEEP, SWITCH, RLController, state_key, update


def controller(table=None, visits=None, epsilon=0.0):
    agent = RLController.__new__(RLController)
    agent._table, agent._visits = table or {}, visits or {}
    agent._epsilon, agent._pending, agent.transitions = epsilon, {}, []
    import random
    agent._rng = random.Random(1)
    return agent


def test_state_buckets():
    assert state_key(10, 0, 1) == "0,1,0"
    assert state_key(25, 6, 11) == "3,4,1"
    assert state_key(40, 3, 5) == "2,2,2"


def test_update_moves_value_towards_reward():
    table, visits = {}, {}
    update(table, visits, [("s", SWITCH, -10.0, "t", 5)])
    assert table["s"] == [0.0, -1.0] and visits["s"] == [0, 1]


def test_learned_values_never_break_safety_limits():
    switch_always = {state_key(g, q, r): [-9.0, 0.0] for g in (10, 20, 40) for q in (0, 1, 3, 6, 11)
                     for r in (0, 1, 3, 6, 11)}
    visits = {key: [1, 1] for key in switch_always}
    agent = controller(switch_always, visits)
    assert not agent._decide("c", 9, 9, 0, 8)  # en az yeşil
    assert not agent._decide("c", 30, 30, 5, 0)  # bekleyen yok
    assert agent._decide("c", 10, 10, 0, 8)
    keep = controller({key: [0.0, -9.0] for key in switch_always}, visits)
    assert not keep._decide("c", 15, 15, 9, 1)
    assert keep._decide("c", 60, 60, 9, 1)  # üst sınır


def test_unknown_state_falls_back_to_rule():
    agent = controller()
    assert agent._decide("c", 10, 10, 0, 4)
    assert not agent._decide("d", 10, 10, 4, 1)
    assert agent._pending["d"][1] == KEEP
