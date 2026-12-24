"""Sabit süreli ve kuyruğa göre ışık kontrolünü aynı taleple karşılaştırır (ADR-0008).

Depo kökünden: python -m simulator.sumo.compare
"""

import argparse
import hashlib
import json
import subprocess
from dataclasses import replace
from math import fsum
from pathlib import Path
from xml.etree import ElementTree as ET

from .analysis import analyze_net
from .demand import generate_routes
from .runtime import load_sumo
from .scenario import PROFILE_INTERVALS, Demand, Scenario, load_scenario
from .signal_control import QueueController

DEFAULT_SIGNALS = Path(__file__).with_name("firat-signals.json")
METHODS = ("sabit", "kuyruk")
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


def simulate(scenario: Scenario, net, routes: Path, lights: list[str], method: str) -> dict:
    """Tek koşu. Bekleme ve varışlar SUMO'nun yolculuk kayıtlarından alınır."""
    if method not in METHODS:
        raise ValueError(f"Bilinmeyen yöntem: {method}")
    traci, _, binary = load_sumo()
    trips = routes.with_name(f"{routes.stem}-{method}-trips.xml")
    label = f"compare-{method}"
    command = [
        binary, "--net-file", str(scenario.network), "--route-files", str(routes),
        "--seed", str(scenario.run.seed), "--step-length", str(scenario.run.step_seconds),
        "--time-to-teleport", "-1", "--collision.action", "warn", "--no-step-log", "--no-warnings",
        "--tripinfo-output", str(trips), "--tripinfo-output.write-unfinished", "true",
    ]
    queues = []
    try:
        traci.start(command, label=label, stdout=subprocess.DEVNULL)
        connection = traci.getConnection(label)
        try:
            controller = QueueController(connection, net, lights) if method == "kuyruk" else None
            for elapsed in range(scenario.run.step_seconds, scenario.run.duration_seconds + 1,
                                 scenario.run.step_seconds):
                connection.simulationStep()
                if controller:
                    controller.step(elapsed)
                queues.append(sum(
                    connection.vehicle.getSpeed(v) < 0.1 for v in connection.vehicle.getIDList()
                ))
        finally:
            connection.close()
    except traci.TraCIException as exc:
        raise RuntimeError(f"SUMO koşusu başarısız: {exc}") from exc

    records = ET.parse(trips).getroot().findall("tripinfo")
    waiting = [float(r.get("waitingTime")) for r in records]
    arrived = sum(float(r.get("arrival")) >= 0 for r in records)
    return {
        "planned": scenario.demand.count,
        "departed": len(records),
        "arrived": arrived,
        "unfinished": scenario.demand.count - arrived,
        "mean_waiting_s": fsum(waiting) / len(waiting) if waiting else 0.0,
        "mean_queue": fsum(queues) / len(queues),
    }


def compare(scenario: Scenario, output: Path, profiles=PROFILES, seeds=SEEDS) -> dict:
    """Her profil ve tohum için iki yöntemi aynı rota dosyasıyla koşturur."""
    if not scenario.network.is_file():
        raise FileNotFoundError(f"SUMO ağı yok: {scenario.network}")
    _, sumolib, _ = load_sumo()
    net = sumolib.net.readNet(str(scenario.network), withInternal=False)
    # Yalnızca araç kavşakları yönetilir; yaya geçidi ışıklarına dokunulmaz.
    analysis = analyze_net(scenario.network)
    lights = sorted({c for j in analysis["signal_junctions"].values() for c in j["controller_ids"]})
    output.mkdir(parents=True, exist_ok=True)
    runs = []
    for profile in profiles:
        for seed in seeds:
            case = with_profile(scenario, profile, seed)
            routes = output / f"{profile}-{seed}.rou.xml"
            generate_routes(net, case, routes)
            for method in METHODS:
                runs.append({"profile": profile, "seed": seed, "method": method,
                             **simulate(case, net, routes, lights, method)})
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
    args = parser.parse_args(argv)
    try:
        results = compare(load_scenario(args.scenario), args.output)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"{args.output / 'results.json'}: {len(results['runs'])} koşu")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
