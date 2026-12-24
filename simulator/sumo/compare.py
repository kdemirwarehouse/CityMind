"""Işık kontrolü yöntemlerini aynı taleple karşılaştırır (ADR-0008, ADR-0009).

Depo kökünden: python -m simulator.sumo.compare
"""

import argparse
import hashlib
import json
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from math import fsum
from pathlib import Path
from xml.etree import ElementTree as ET

from .analysis import analyze_net
from .demand import generate_routes
from .rl_control import RLController
from .runtime import load_sumo
from .scenario import PROFILE_INTERVALS, Demand, Scenario, load_scenario
from .signal_control import QueueController

DEFAULT_SIGNALS = Path(__file__).with_name("firat-signals.json")
METHODS = ("sabit", "kuyruk")
POLICY = Path(__file__).with_name("rl-policy.json")
PROFILES = ("low", "normal", "evening", "morning")
SEEDS = tuple(range(1, 11))


def with_profile(scenario: Scenario, profile: str, seed: int) -> Scenario:
    """Profilin kalkış aralığıyla süreyi dolduran talep; diğer ayarlar aynı kalır."""
    interval = PROFILE_INTERVALS[profile]
    demand = Demand(
        profile, 1 + (scenario.run.duration_seconds - 1) // interval, interval,
        scenario.demand.pattern, scenario.demand.min_trip_m,
    )
    return replace(scenario, demand=demand, run=replace(scenario.run, seed=seed))


def simulate(scenario: Scenario, routes: Path, lights: list[str], method: str,
             policy: dict | None = None, epsilon: float = 0.0) -> dict:
    """Tek koşu. Bekleme, varış ve kuyruk SUMO'nun kendi çıktılarından alınır."""
    if method not in (*METHODS, "rl") or (method == "rl" and policy is None):
        raise ValueError(f"Bilinmeyen yöntem: {method}")
    traci, sumolib, binary = load_sumo()
    trips = routes.with_name(f"{routes.stem}-{method}-trips.xml")
    summary = routes.with_name(f"{routes.stem}-{method}-summary.xml")
    command = [
        binary, "--net-file", str(scenario.network), "--route-files", str(routes),
        "--seed", str(scenario.run.seed), "--step-length", str(scenario.run.step_seconds),
        "--time-to-teleport", "-1", "--collision.action", "warn", "--no-step-log", "--no-warnings",
        "--tripinfo-output", str(trips), "--tripinfo-output.write-unfinished", "true",
        "--summary-output", str(summary),
    ]
    duration, step = scenario.run.duration_seconds, scenario.run.step_seconds
    if method == "sabit":
        # Kontrol yok: TraCI gerekmez, aynı motor doğrudan çalışır.
        subprocess.run([*command, "--end", str(duration)], check=True, stdout=subprocess.DEVNULL, timeout=600)
    else:
        net = sumolib.net.readNet(str(scenario.network), withInternal=False)
        label = f"compare-{os.getpid()}"
        try:
            traci.start(command, label=label, stdout=subprocess.DEVNULL)
            connection = traci.getConnection(label)
            try:
                if method == "rl":
                    controller = RLController(connection, net, lights, policy["q"], policy["visits"],
                                              epsilon, scenario.run.seed)
                else:
                    controller = QueueController(connection, net, lights)
                for elapsed in range(step, duration + 1, step):
                    connection.simulationStep()
                    controller.step(elapsed)
            finally:
                connection.close()
        except (traci.TraCIException, traci.FatalTraCIError) as exc:
            raise RuntimeError(f"SUMO koşusu başarısız: {exc}") from exc

    records = ET.parse(trips).getroot().findall("tripinfo")
    waiting = [float(r.get("waitingTime")) for r in records]
    arrived = sum(float(r.get("arrival")) >= 0 for r in records)
    queues = [int(r.get("halting")) for r in ET.parse(summary).getroot().findall("step")][: duration // step]
    result = {
        "planned": scenario.demand.count,
        "departed": len(records),
        "arrived": arrived,
        "unfinished": scenario.demand.count - arrived,
        "mean_waiting_s": fsum(waiting) / len(waiting) if waiting else 0.0,
        "mean_queue": fsum(queues) / len(queues),
    }
    if method == "rl" and epsilon:
        result["transitions"] = controller.transitions
    return result


def controlled_lights(analysis: dict) -> list[str]:
    return sorted({c for j in analysis["signal_junctions"].values() for c in j["controller_ids"]})


def compare(scenario: Scenario, output: Path, profiles=PROFILES, seeds=SEEDS,
            policy: dict | None = None, workers: int = 3) -> dict:
    """Her profil ve tohum için iki yöntemi aynı rota dosyasıyla koşturur."""
    if not scenario.network.is_file():
        raise FileNotFoundError(f"SUMO ağı yok: {scenario.network}")
    _, sumolib, _ = load_sumo()
    net = sumolib.net.readNet(str(scenario.network), withInternal=False)
    # Yalnızca araç kavşakları yönetilir; yaya geçidi ışıklarına dokunulmaz.
    analysis = analyze_net(scenario.network)
    lights = controlled_lights(analysis)
    methods = METHODS if policy is None else (*METHODS, "rl")
    output.mkdir(parents=True, exist_ok=True)
    cases = []
    for profile in profiles:
        for seed in seeds:
            case = with_profile(scenario, profile, seed)
            routes = output / f"{profile}-{seed}.rou.xml"
            generate_routes(net, case, routes)
            cases.extend((profile, seed, method, case, routes) for method in methods)
    # Koşular birbirinden bağımsızdır; sıra ve sonuçlar işçi sayısından etkilenmez.
    with ProcessPoolExecutor(max_workers=min(workers, os.cpu_count() or 1)) as pool:
        futures = [pool.submit(simulate, case, routes, lights, method, policy)
                   for _, _, method, case, routes in cases]
        runs = [
            {"profile": profile, "seed": seed, "method": method, **future.result()}
            for (profile, seed, method, _, _), future in zip(cases, futures)
        ]
    with scenario.network.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    results = {
        "net_sha256": digest,
        "duration_seconds": scenario.run.duration_seconds,
        "pattern": scenario.demand.pattern,
        "controlled_lights": len(lights),
        "runs": runs,
    }
    (output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SIGNALS)
    parser.add_argument("--output", type=Path, default=Path("build/signal-compare"))
    parser.add_argument("--policy", type=Path, default=POLICY, help="RL tablosu; dosya yoksa RL atlanır")
    parser.add_argument("--workers", type=int, default=3, help="aynı anda koşu; bellek azsa düşürün")
    args = parser.parse_args(argv)
    try:
        policy = json.loads(args.policy.read_text(encoding="utf-8")) if args.policy.is_file() else None
        results = compare(load_scenario(args.scenario), args.output, policy=policy, workers=args.workers)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"{args.output / 'results.json'}: {len(results['runs'])} koşu")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
