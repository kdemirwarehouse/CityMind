"""RL ışık tablosunu eğitir (ADR-0009).

Depo kökünden: python -m simulator.sumo.train
"""

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .analysis import analyze_net
from .compare import DEFAULT_SIGNALS, POLICY, PROFILES, controlled_lights, simulate, with_profile
from .demand import generate_routes
from .rl_control import update
from .runtime import load_sumo
from .scenario import Scenario, load_scenario

ROUNDS = 30
FIRST_SEED = 101
EPSILON = (0.3, 0.02)


def epsilon_for(round_index: int, rounds: int) -> float:
    start, end = EPSILON
    return start + (end - start) * round_index / max(1, rounds - 1)


def train(scenario: Scenario, output: Path, rounds: int = ROUNDS, profiles=PROFILES) -> dict:
    """Her turda profiller aynı tabloyla paralel koşar; sonuç işçi sayısından bağımsızdır."""
    _, sumolib, _ = load_sumo()
    net = sumolib.net.readNet(str(scenario.network), withInternal=False)
    lights = controlled_lights(analyze_net(scenario.network))
    output.mkdir(parents=True, exist_ok=True)
    policy = {"q": {}, "visits": {}}
    history, seed = [], FIRST_SEED
    with ProcessPoolExecutor(max_workers=min(len(profiles), os.cpu_count() or 1)) as pool:
        for index in range(rounds):
            futures = []
            for profile in profiles:
                case = with_profile(scenario, profile, seed)
                routes = output / f"train-{seed}.rou.xml"
                generate_routes(net, case, routes)
                futures.append(pool.submit(
                    simulate, case, routes, lights, "rl", policy, epsilon_for(index, rounds)))
                seed += 1
            results = [future.result() for future in futures]
            for result in results:
                update(policy["q"], policy["visits"], result["transitions"])
            history.append({profile: round(r["mean_waiting_s"], 2) for profile, r in zip(profiles, results)})
            print(f"tur {index + 1}/{rounds}: {history[-1]}", flush=True)
    policy["training"] = {"rounds": rounds, "episodes": seed - FIRST_SEED,
                          "seeds": [FIRST_SEED, seed - 1], "mean_waiting_s": history}
    return policy


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SIGNALS)
    parser.add_argument("--output", type=Path, default=Path("build/signal-train"))
    parser.add_argument("--policy", type=Path, default=POLICY)
    args = parser.parse_args(argv)
    try:
        policy = train(load_scenario(args.scenario), args.output)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    args.policy.write_text(json.dumps(policy, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
