"""Gerçek bir koşudan sumo-gui ekran görüntüsü alır (masaüstü oturumu gerekir).

Depo kökünden: python -m scripts.gui_snapshot
Görüntü, kuyruk kuralıyla yönetilen bir kavşak grubunda en çok aracın
bulunduğu anı gösterir. Araçlar görünsün diye 3 kat büyük çizilir.
"""

import argparse
import shutil
import time
from pathlib import Path

from simulator.sumo.analysis import analyze_net
from simulator.sumo.compare import DEFAULT_SIGNALS, controlled_lights
from simulator.sumo.demand import generate_routes
from simulator.sumo.runtime import load_sumo
from simulator.sumo.scenario import load_scenario
from simulator.sumo.signal_control import QueueController

# C grubu (K8-K10), bkz. docs/asama-3-kavsak-listesi.md
FOCUS = ("signal_4364549705", "signal_4364549706", "signal_4364549707")
HALF_WIDTH_M = 90
# Pencere yeniden çizilmeden alınan görüntü eski bir kareyi gösterir.
REDRAW_WAIT_S = 1.5
VIEW_SETTINGS = (
    '<viewsettings><scheme name="real world">'
    '<vehicles vehicle_exaggeration="3"/></scheme></viewsettings>'
)


def snapshot(target: Path, seconds: int, work: Path) -> int:
    """Önce arayüzsüz koşuda en kalabalık anı bulur, sonra aynı koşuyu o ana kadar çizer."""
    traci, sumolib, binary = load_sumo()
    gui = shutil.which("sumo-gui") or str(Path(binary).with_name(Path(binary).name.replace("sumo", "sumo-gui")))
    scenario = load_scenario(DEFAULT_SIGNALS)
    net = sumolib.net.readNet(str(scenario.network), withInternal=False)
    lights = controlled_lights(analyze_net(scenario.network))
    work.mkdir(parents=True, exist_ok=True)
    routes, settings = work / "gui.rou.xml", work / "view.xml"
    generate_routes(net, scenario, routes)
    settings.write_text(VIEW_SETTINGS, encoding="utf-8")
    points = [net.getNode(node).getCoord() for node in FOCUS]
    x, y = (sum(axis) / len(points) for axis in zip(*points))
    common = ["--net-file", str(scenario.network), "--route-files", str(routes),
              "--seed", str(scenario.run.seed), "--time-to-teleport", "-1", "--no-warnings"]

    def run(command: list[str], label: str, until: int, on_step) -> None:
        traci.start([*command, *common], label=label)
        connection = traci.getConnection(label)
        try:
            controller = QueueController(connection, net, lights)
            for second in range(1, until + 1):
                connection.simulationStep()
                controller.step(second)
                on_step(connection, second)
        finally:
            connection.close()

    counts = {}

    def count(connection, second):
        positions = map(connection.vehicle.getPosition, connection.vehicle.getIDList())
        counts[second] = sum(abs(px - x) < HALF_WIDTH_M and abs(py - y) < HALF_WIDTH_M for px, py in positions)

    run([binary, "--no-step-log"], "count", seconds, count)
    busiest = max(counts, key=counts.get)
    target.parent.mkdir(parents=True, exist_ok=True)

    def capture(connection, second):
        view = connection.gui.DEFAULT_VIEW
        if second == 1:
            connection.gui.setBoundary(view, x - HALF_WIDTH_M, y - HALF_WIDTH_M,
                                       x + HALF_WIDTH_M, y + HALF_WIDTH_M)
        if second == busiest:
            time.sleep(REDRAW_WAIT_S)
            connection.gui.screenshot(view, str(target.resolve()))
            connection.simulationStep()  # görüntü bu adımda yazılır

    run([gui, "--start", "--quit-on-end", "--gui-settings-file", str(settings),
         "--window-size", "1400,900"], "gui", busiest, capture)
    print(f"Görüntü {busiest}. saniyeden alındı.")
    return busiest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("docs/images/sumo-gui.png"))
    parser.add_argument("--seconds", type=int, default=900)
    args = parser.parse_args(argv)
    snapshot(args.output, args.seconds, Path("build/gui-snapshot"))
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
