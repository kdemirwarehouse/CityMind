"""Kampüs ring hattını arka plan trafiğiyle koşturur (ADR-0010).

Depo kökünden: python -m simulator.sumo.ring
Güzergâh açık kaynaklardan; sefer sıklığı ve yolcu talebi sentetiktir.
"""

import argparse
import hashlib
import json
import os
import random
import subprocess
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from math import ceil, fsum
from pathlib import Path
from xml.etree import ElementTree as ET

from .analysis import analyze_net
from .compare import DEFAULT_SIGNALS, METHODS, controlled_lights, with_profile
from .demand import generate_routes
from .ring_route import STOPS_FILE, plan_route
from .runtime import load_sumo
from .scenario import Scenario, load_scenario
from .signal_control import QueueController

DURATION_S = 6300
HEADWAYS_MIN = (5, 10, 15)
SEEDS = tuple(range(1, 11))
PROFILE = "normal"
PASSENGER_WINDOW = (1800, 3600)
PASSENGER_EVERY_S = 10
# Bu kadar kesintisiz duran otobüs kilitlenmiş sayılır.
STUCK_AFTER_S = 600
# Yakın kavşaklarda uzun araçlar karşılıklı yol bekleyip kilitlenebilir (ADR-0010).
IGNORE_BLOCKER_S = 60
CAPACITY = 80
DWELL_S = 20
LINE = "ring"


def passengers(stops: list[dict], seed: int, window=PASSENGER_WINDOW, every=PASSENGER_EVERY_S) -> list[tuple]:
    """(geliş anı, biniş, iniş). İniş hattın ilerisinde ve farklı adlı bir duraktır."""
    rng = random.Random(seed)
    pairs = [
        (i, j) for i in range(len(stops)) for j in range(i + 1, len(stops))
        if stops[i]["name"] != stops[j]["name"]
    ]
    return [(second, *rng.choice(pairs)) for second in range(*window, every)]


def write_stops(plan: dict, path: Path) -> None:
    root = ET.Element("additional")
    for stop in plan["stops"]:
        ET.SubElement(root, "busStop", id=stop["id"], name=stop["name"], lane=stop["lane"],
                      startPos=str(stop["start"]), endPos=str(stop["end"]), friendlyPos="true")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def write_line(plan: dict, demand: list[tuple], headway_s: int, duration_s: int, path: Path) -> None:
    """Otobüsleri ve yolcuları kalkış sırasıyla tek rota dosyasına yazar."""
    stops = plan["stops"]
    root = ET.Element("routes")
    ET.SubElement(root, "vType", id=LINE, vClass="passenger", guiShape="bus", length="12",
                  personCapacity=str(CAPACITY), accel="1.2", decel="4.0")
    ET.SubElement(root, "route", id=LINE, edges=" ".join(plan["route"]))
    events = [(second, 0, number) for number, second in enumerate(range(0, duration_s, headway_s))]
    events += [(second, 1, number) for number, (second, _, _) in enumerate(demand)]
    for second, kind, number in sorted(events):
        if kind == 0:
            bus = ET.SubElement(root, "vehicle", id=f"{LINE}-{number}", type=LINE, route=LINE,
                                line=LINE, depart=str(second))
            for stop in stops:
                ET.SubElement(bus, "stop", busStop=stop["id"], duration=str(DWELL_S))
        else:
            _, origin, destination = demand[number]
            person = ET.SubElement(root, "person", id=f"yolcu-{number}", depart=str(second))
            ET.SubElement(person, "stop", busStop=stops[origin]["id"], duration="1")
            ET.SubElement(person, "ride", busStop=stops[destination]["id"], lines=LINE)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def measure(trips: Path, demand: list[tuple], duration_s: int, headway_s: int) -> dict:
    """Bekleme, binemeyenler için koşu sonuna kadar geçen süreyi de kapsar."""
    root = ET.parse(trips).getroot()
    rides = {p.get("id"): p.find("ride") for p in root.findall("personinfo")}
    waiting, in_vehicle, boarded = [], [], 0
    for number, (second, _, _) in enumerate(demand):
        ride = rides.get(f"yolcu-{number}")
        depart = float(ride.get("depart")) if ride is not None else -1
        ready = second + 1  # duraktaki 1 saniyelik yerleşme adımı
        if depart < 0:
            waiting.append(duration_s - ready)
            continue
        boarded += 1
        waiting.append(depart - ready)
        if float(ride.get("arrival")) >= 0:
            in_vehicle.append(float(ride.get("duration")))
    vehicles = root.findall("tripinfo")
    tours = [float(v.get("duration")) for v in vehicles
             if v.get("id").startswith(f"{LINE}-") and float(v.get("arrival")) >= 0]
    cars = [float(v.get("waitingTime")) for v in vehicles if not v.get("id").startswith(f"{LINE}-")]
    tour = fsum(tours) / len(tours) if tours else None
    stuck = sum(
        v.get("id").startswith(f"{LINE}-") and float(v.get("arrival")) < 0
        and float(v.get("waitingTime")) > STUCK_AFTER_S  # durak beklemesi dahil degğil
        for v in vehicles
    )
    return {
        "passengers": len(demand), "boarded": boarded, "completed": len(in_vehicle),
        "mean_wait_s": fsum(waiting) / len(waiting),
        "mean_ride_s": fsum(in_vehicle) / len(in_vehicle) if in_vehicle else None,
        "tours": len(tours), "mean_tour_s": tour, "stuck_buses": stuck,
        "buses_needed": ceil(tour / headway_s) if tour else None,
        "car_mean_waiting_s": fsum(cars) / len(cars) if cars else 0.0,
    }


def simulate(scenario: Scenario, plan: dict, cars: Path, lights: list[str], method: str,
             headway_min: int, window=PASSENGER_WINDOW) -> dict:
    traci, sumolib, binary = load_sumo()
    stem = cars.with_name(f"{cars.stem}-{method}-{headway_min}")
    stops, line, trips = (Path(f"{stem}-{name}.xml") for name in ("stops", "line", "trips"))
    demand = passengers(plan["stops"], scenario.run.seed, window)
    duration = scenario.run.duration_seconds
    write_stops(plan, stops)
    write_line(plan, demand, headway_min * 60, duration, line)
    command = [
        binary, "--net-file", str(scenario.network), "--additional-files", str(stops),
        "--route-files", f"{cars},{line}", "--seed", str(scenario.run.seed),
        "--time-to-teleport", "-1", "--ignore-junction-blocker", str(IGNORE_BLOCKER_S), "--collision.action", "warn", "--no-step-log", "--no-warnings",
        "--tripinfo-output", str(trips), "--tripinfo-output.write-unfinished", "true",
    ]
    if method == "sabit":
        subprocess.run([*command, "--end", str(duration)], check=True, stdout=subprocess.DEVNULL, timeout=900)
    else:
        net = sumolib.net.readNet(str(scenario.network), withInternal=False)
        label = f"ring-{os.getpid()}"
        try:
            traci.start(command, label=label, stdout=subprocess.DEVNULL)
            connection = traci.getConnection(label)
            try:
                controller = QueueController(connection, net, lights)
                for second in range(1, duration + 1):
                    connection.simulationStep()
                    controller.step(second)
            finally:
                connection.close()
        except (traci.TraCIException, traci.FatalTraCIError) as exc:
            raise RuntimeError(f"SUMO koşusu başarısız: {exc}") from exc
    return measure(trips, demand, duration, headway_min * 60)


def _write_cars(scenario: Scenario, path: Path) -> None:
    _, sumolib, _ = load_sumo()
    generate_routes(sumolib.net.readNet(str(scenario.network), withInternal=False), scenario, path)


def run_ring(scenario: Scenario, output: Path, plan: dict, lights: list[str],
             headways=HEADWAYS_MIN, seeds=SEEDS, window=PASSENGER_WINDOW, workers: int = 8) -> dict:
    """Her sıklık, ışık yöntemi ve tohum aynı arka plan trafiğiyle koşar."""
    output.mkdir(parents=True, exist_ok=True)
    traffic = [(seed, with_profile(scenario, PROFILE, seed), output / f"cars-{seed}.rou.xml") for seed in seeds]
    with ProcessPoolExecutor(max_workers=min(workers, os.cpu_count() or 1)) as pool:
        list(pool.map(_write_cars, [case for _, case, _ in traffic], [cars for _, _, cars in traffic]))
        cases = [(headway, method, seed, case, cars) for seed, case, cars in traffic
                 for headway in headways for method in METHODS]
        futures = [pool.submit(simulate, case, plan, cars, lights, method, headway, window)
                   for headway, method, _, case, cars in cases]
        runs = [
            {"headway_min": headway, "method": method, "seed": seed, **future.result()}
            for (headway, method, seed, _, _), future in zip(cases, futures)
        ]
    with scenario.network.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    results = {
        "net_sha256": digest, "duration_seconds": scenario.run.duration_seconds,
        "passenger_every_s": PASSENGER_EVERY_S, "capacity": CAPACITY,
        "ignore_junction_blocker_s": IGNORE_BLOCKER_S,
        "route": {"length_m": plan["length_m"], "stops": [s["name"] for s in plan["stops"]]},
        "runs": runs,
    }
    (output / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    return results


def merge(parts: list[dict]) -> dict:
    """Tohum tohum alınan sonuçları birleştirir; ağ ve ayarlar aynı olmalıdır."""
    head = {key: value for key, value in parts[0].items() if key != "runs"}
    if any({key: value for key, value in part.items() if key != "runs"} != head for part in parts):
        raise ValueError("Parçalar farklı ağ veya ayarlarla üretilmiş; çıktı dizinini temizleyin.")
    return {**head, "runs": [run for part in parts for run in part["runs"]]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SIGNALS)
    parser.add_argument("--stops", type=Path, default=STOPS_FILE)
    parser.add_argument("--output", type=Path, default=Path("build/ring"))
    parser.add_argument("--workers", type=int, default=3, help="aynı anda koşu; bellek azsa düşürün")
    parser.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS),
                        help="yalnızca bu tohumları koş; bitenler yeniden hesaplanmaz")
    args = parser.parse_args(argv)
    try:
        scenario = load_scenario(args.scenario)
        scenario = replace(scenario, run=replace(scenario.run, duration_seconds=DURATION_S))
        plan = plan_route(scenario.network, args.stops)
        lights = controlled_lights(analyze_net(scenario.network))
        for seed in args.seeds:
            part = args.output / f"seed-{seed}"
            if not (part / "results.json").is_file():
                run_ring(scenario, part, plan, lights, seeds=(seed,), workers=args.workers)
                print(f"tohum {seed} bitti", flush=True)
        done = sorted(args.output.glob("seed-*/results.json"), key=lambda p: int(p.parent.name.split("-")[1]))
        results = merge([json.loads(p.read_text(encoding="utf-8")) for p in done])
        (args.output / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                                                  encoding="utf-8")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(f"{args.output / 'results.json'}: {len(results['runs'])} koşu")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
