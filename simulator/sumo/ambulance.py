"""Ambulansı öncelik kapalı ve açıkken aynı trafikte koşturur (ADR-0012).

Depo kökünden: python -m simulator.sumo.ambulance
Trafik talebi ve ambulansın görevi sentetiktir.
"""

import argparse
import hashlib
import json
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from math import fsum
from pathlib import Path
from xml.etree import ElementTree as ET

from .analysis import analyze_net
from .compare import DEFAULT_SIGNALS, PROFILES, SEEDS, controlled_lights, with_profile
from .demand import generate_routes
from .runtime import load_sumo
from .scenario import Scenario, load_scenario
from .signal_control import HOLD_S, MIN_GREEN_S, is_green_phase

CONFIG = Path(__file__).with_name("ambulance.json")
AMBULANCE = "ambulans"
DETECT_M = 200
METHODS = ("kapali", "acik")
RECORD_PROFILE, RECORD_SEED, RECORD_EVERY_S = "morning", 1, 2
# Ek tarama: tohum başına kalkış kayar, 10 tohum 90 s'lik ışık döngüsünü örnekler.
STAGGER_S = 9


class Priority:
    """Yaklaşan ambulansa yeşil verir; faz sırasını ve sarıyı değiştirmez."""

    def __init__(self, connection, light_ids, vehicle: str = AMBULANCE):
        self._api = connection.trafficlight
        self._vehicles = connection.vehicle
        self._vehicle = vehicle
        self._phases = {
            light: list(self._api.getAllProgramLogics(light)[0].phases) for light in light_ids
        }
        self._seen: dict[str, tuple[int, int]] = {}  # ışık -> (faz, başladığı saniye)
        self._held: set[str] = set()

    def _demands(self) -> dict[str, int]:
        """Algılama uzaklığındaki ışıklar ve ambulansın oradaki bağlantı sırası."""
        if self._vehicle not in self._vehicles.getIDList():
            return {}
        demands: dict[str, int] = {}
        for light, link, distance, _ in self._vehicles.getNextTLS(self._vehicle):
            if light in self._phases and distance <= DETECT_M:
                demands.setdefault(light, link)
        return demands

    def step(self, now_s: int) -> None:
        demands = self._demands()
        for light, phases in self._phases.items():
            phase = self._api.getPhase(light)
            if self._seen.get(light, (None,))[0] != phase:
                self._seen[light] = (phase, now_s)
                self._held.discard(light)
            green_for = now_s - self._seen[light][1]
            state = phases[phase].state
            if light not in demands:
                if light in self._held:  # ambulans geçti: programın kalan süresine dön
                    self._api.setPhaseDuration(light, max(1, phases[phase].duration - green_for))
                    self._held.discard(light)
                continue
            if not is_green_phase(state):
                continue  # sarı kendi süresiyle biter
            if state[demands[light]] in "Gg":
                self._api.setPhaseDuration(light, HOLD_S)
                self._held.add(light)
            elif green_for >= MIN_GREEN_S:
                self._api.setPhase(light, (phase + 1) % len(phases))


def write_ambulance(config: dict, path: Path) -> None:
    """Rotayı SUMO kendisi bulur (en kısa yol)."""
    root = ET.Element("routes")
    ET.SubElement(root, "vType", id=AMBULANCE, vClass="emergency", guiShape="emergency",
                  speedFactor="1", speedDev="0")
    ET.SubElement(root, "trip", {
        "id": AMBULANCE, "type": AMBULANCE, "depart": str(config["depart_s"]), "departLane": "best",
        "from": config["origin_edge"], "to": config["destination_edge"],
    })
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def measure(trips: Path, summary: Path, duration_s: int) -> dict:
    """Ambulans ayrı, diğer araçlar ayrı. Varamayan ambulansın süresi None kalır."""
    records = ET.parse(trips).getroot().findall("tripinfo")
    ambulance = next((r for r in records if r.get("id") == AMBULANCE), None)
    others = [r for r in records if r.get("id") != AMBULANCE]
    arrived = ambulance is not None and float(ambulance.get("arrival")) >= 0
    queues = [int(r.get("halting")) for r in ET.parse(summary).getroot().findall("step")][:duration_s]
    waiting = [float(r.get("waitingTime")) for r in others]
    return {
        # Ağa girmek için beklenen süre de sayılır.
        "ambulance_s": float(ambulance.get("departDelay")) + float(ambulance.get("duration"))
        if arrived else None,
        "ambulance_waiting_s": float(ambulance.get("waitingTime")) if arrived else None,
        "others_waiting_s": fsum(waiting) / len(waiting) if waiting else 0.0,
        "others_arrived": sum(float(r.get("arrival")) >= 0 for r in others),
        "mean_queue": fsum(queues) / len(queues),
    }


def simulate(scenario: Scenario, cars: Path, ambulance: Path, lights: list[str], method: str,
             record: bool = False) -> dict:
    """Tek koşu. record=True ise ekranda oynatılacak kareler de döner."""
    if method not in METHODS:
        raise ValueError(f"Bilinmeyen yöntem: {method}")
    traci, sumolib, binary = load_sumo()
    stem = cars.with_name(f"{cars.stem}-{method}")
    trips, summary = Path(f"{stem}-trips.xml"), Path(f"{stem}-summary.xml")
    command = [
        binary, "--net-file", str(scenario.network), "--route-files", f"{cars},{ambulance}",
        "--seed", str(scenario.run.seed), "--step-length", "1", "--time-to-teleport", "-1",
        "--collision.action", "warn", "--no-step-log", "--no-warnings",
        "--tripinfo-output", str(trips), "--tripinfo-output.write-unfinished", "true",
        "--summary-output", str(summary),
    ]
    label = f"ambulance-{os.getpid()}"
    frames = []
    try:
        traci.start(command, label=label, stdout=subprocess.DEVNULL)
        connection = traci.getConnection(label)
        try:
            priority = Priority(connection, lights) if method == "acik" else None
            for second in range(1, scenario.run.duration_seconds + 1):
                connection.simulationStep()
                if priority:
                    priority.step(second)
                if record and second % RECORD_EVERY_S == 0:
                    frames.append(_frame(connection, second, lights))
        finally:
            connection.close()
    except (traci.TraCIException, traci.FatalTraCIError) as exc:
        raise RuntimeError(f"SUMO koşusu başarısız: {exc}") from exc
    result = measure(trips, summary, scenario.run.duration_seconds)
    if record:
        result["frames"] = frames
    return result


def _frame(connection, second: int, lights: list[str]) -> dict:
    """O anki araç sayıları, ambulansın konumu ve önündeki ışıkların ona gösterdiği renk."""
    vehicles, edges, frame = connection.vehicle, {}, {"t": second, "ambulance": None, "lights": {}}
    for vehicle in vehicles.getIDList():
        if vehicle == AMBULANCE:
            x, y = vehicles.getPosition(vehicle)
            lon, lat = connection.simulation.convertGeo(x, y)
            frame["ambulance"] = [round(lat, 6), round(lon, 6)]
            for light, _, _, state in vehicles.getNextTLS(vehicle):
                if light in lights:
                    frame["lights"].setdefault(light, state)
            continue
        edge = vehicles.getRoadID(vehicle)
        if not edge.startswith(":"):
            edges[edge] = edges.get(edge, 0) + 1
    frame["edges"] = edges
    return frame


def recording(scenario: Scenario, results: dict, route: list[str], lights: list[str]) -> dict:
    """Ekranın sunucusuz oynatabilmesi için yol çizgileriyle birlikte tek nesne."""
    traci, sumolib, binary = load_sumo()
    net = sumolib.net.readNet(str(scenario.network), withInternal=False)
    depart = json.loads(CONFIG.read_text(encoding="utf-8"))["depart_s"]
    # Yavaş olan ambulans varana kadar (20 s pay) gösterilir.
    last = depart + max(r["ambulance_s"] or scenario.run.duration_seconds for r in results.values()) + 20
    for result in results.values():
        result["frames"] = [f for f in result["frames"] if depart - 10 <= f["t"] <= last]
    used = sorted({edge for r in results.values() for f in r["frames"] for edge in f["edges"]} | set(route))
    signal_positions = {}
    label = f"ambulance-geo-{os.getpid()}"
    traci.start([binary, "--net-file", str(scenario.network), "--no-step-log"], label=label)
    connection = traci.getConnection(label)
    try:
        def latlon(x, y):
            lon, lat = connection.simulation.convertGeo(x, y)
            return [round(lat, 6), round(lon, 6)]

        roads = {e: [latlon(x, y) for x, y in net.getEdge(e).getShape()] for e in used}
        lengths = {e: round(net.getEdge(e).getLength(), 1) for e in used}
        # Işığın haritadaki yeri, rotada ona giren parçanın ucudur.
        for first, second in zip(route, route[1:]):
            for link in net.getEdge(first).getConnections(net.getEdge(second)):
                if link.getTLSID() in lights:
                    signal_positions[link.getTLSID()] = latlon(*net.getEdge(first).getShape()[-1])
    finally:
        connection.close()
    return {
        "roads": roads, "lengths": lengths, "route": route, "lights": signal_positions, "runs": results,
    }


def route_of(scenario: Scenario, config: dict) -> list[str]:
    _, sumolib, _ = load_sumo()
    net = sumolib.net.readNet(str(scenario.network), withInternal=False)
    path, _ = net.getShortestPath(
        net.getEdge(config["origin_edge"]), net.getEdge(config["destination_edge"]), vClass="emergency"
    )
    if not path:
        raise ValueError("Ambulans için rota bulunamadı.")
    return [edge.getID() for edge in path]


def run(scenario: Scenario, output: Path, config: dict, lights: list[str], profiles=PROFILES,
        seeds=SEEDS, workers: int = 2, stagger_s: int = 0) -> dict:
    """Her profil ve tohumda iki durum aynı trafik ve aynı ambulansla koşar."""
    if not scenario.network.is_file():
        raise FileNotFoundError(f"SUMO ağı yok: {scenario.network}")
    _, sumolib, _ = load_sumo()
    net = sumolib.net.readNet(str(scenario.network), withInternal=False)
    output.mkdir(parents=True, exist_ok=True)
    cases = []
    for profile in profiles:
        for seed in seeds:
            case = with_profile(scenario, profile, seed)
            cars = output / f"{profile}-{seed}.rou.xml"
            generate_routes(net, case, cars)
            depart = config["depart_s"] + stagger_s * (seed - 1)
            ambulance = output / f"ambulance-{depart}.rou.xml"
            write_ambulance({**config, "depart_s": depart}, ambulance)
            cases.extend((profile, seed, method, case, cars, ambulance) for method in METHODS)
    with ProcessPoolExecutor(max_workers=min(workers, os.cpu_count() or 1)) as pool:
        futures = [pool.submit(simulate, case, cars, ambulance, lights, method)
                   for _, _, method, case, cars, ambulance in cases]
        runs = [
            {"profile": profile, "seed": seed, "method": method, **future.result()}
            for (profile, seed, method, *_), future in zip(cases, futures)
        ]
    with scenario.network.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    results = {
        "net_sha256": digest, "duration_seconds": scenario.run.duration_seconds,
        "controlled_lights": len(lights), "ambulance": config, "detect_m": DETECT_M,
        "min_green_s": MIN_GREEN_S, "stagger_s": stagger_s, "runs": runs,
    }
    (output / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    return results


def record(scenario: Scenario, output: Path, config: dict, lights: list[str], profile: str = RECORD_PROFILE,
           seed: int = RECORD_SEED) -> dict:
    _, sumolib, _ = load_sumo()
    case = with_profile(scenario, profile, seed)
    output.mkdir(parents=True, exist_ok=True)
    cars, ambulance = output / "record.rou.xml", output / "ambulance.rou.xml"
    write_ambulance(config, ambulance)
    generate_routes(sumolib.net.readNet(str(scenario.network), withInternal=False), case, cars)
    results = {m: simulate(case, cars, ambulance, lights, m, record=True) for m in METHODS}
    data = recording(case, results, route_of(case, config), lights)
    return {"profile": profile, "seed": seed, "depart_s": config["depart_s"],
            "origin": config["origin_name"], "destination": config["destination_name"], **data}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", type=Path, default=DEFAULT_SIGNALS)
    parser.add_argument("--output", type=Path, default=Path("build/ambulance"))
    parser.add_argument("--recording", type=Path, default=Path("dashboard/data/ambulans.json"))
    parser.add_argument("--workers", type=int, default=2, help="aynı anda koşu; bellek azsa 1")
    args = parser.parse_args(argv)
    try:
        scenario = load_scenario(args.scenario)
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        lights = controlled_lights(analyze_net(scenario.network))
        results = run(scenario, args.output, config, lights, workers=args.workers)
        run(scenario, args.output / "kalkis-taramasi", config, lights, workers=args.workers, stagger_s=STAGGER_S)
        data = record(scenario, args.output, config, lights)
        args.recording.parent.mkdir(parents=True, exist_ok=True)
        args.recording.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
                                  encoding="utf-8", newline="\n")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(f"{args.output / 'results.json'}: {len(results['runs'])} koşu; kayıt {args.recording}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
