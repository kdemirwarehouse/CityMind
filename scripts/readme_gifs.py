"""README GIF'lerini gerçek SUMO koşularından üretir.

Depo kökünden: python -m scripts.readme_gifs        (hepsi)
              python -m scripts.readme_gifs isik    (yalnız biri)
Gerekenler: requirements-gifs.txt ve hazır build/firat-v2 ağı. Trafik talebi sentetiktir.
"""

import argparse
import json
import subprocess
from functools import lru_cache
from pathlib import Path

from matplotlib import font_manager
from PIL import Image, ImageDraw, ImageFont

from scripts.readme_images import road_segments
from simulator.sumo.analysis import analyze_net
from simulator.sumo.compare import DEFAULT_SIGNALS, controlled_lights, with_profile
from simulator.sumo.demand import generate_routes
from simulator.sumo.runtime import load_sumo
from simulator.sumo.scenario import load_scenario
from simulator.sumo.signal_control import QueueController

IMAGES = Path("docs/images")
WORK = Path("build/readme-gifs")
FPS = 10
WIDTH = 720  # telefonda yarıya küçülür; yazılar bu yüzden büyük
MAX_BYTES = 5 * 1024 * 1024
NOTE = "Trafik talebi sentetiktir · © OpenStreetMap contributors"

WHITE, TEXT, MUTED = "#ffffff", "#191919", "#555555"
ROAD, ROAD_MAIN, ROUTE = "#d4d4d4", "#a8a8a8", "#c9bdf5"
MOVING, STOPPED, PURPLE = "#1f5fbf", "#d7191c", "#6a4ce2"
LIGHT_COLORS = {"G": "#1a9850", "g": "#1a9850", "y": "#f4b400", "r": "#d73027"}


@lru_cache
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    # matplotlib ile gelen DejaVu: Türkçe harfler her işletim sisteminde aynı görünür.
    weight = "bold" if bold else "normal"
    return ImageFont.truetype(font_manager.findfont(font_manager.FontProperties(weight=weight)), size)


def number(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


class View:
    """Ağ koordinatlarını (metre) oranı koruyarak panel pikseline çevirir."""

    def __init__(self, box: tuple[float, float, float, float], size: tuple[int, int]):
        x0, y0, x1, y1 = box
        self.size = size
        self.scale = min(size[0] / (x1 - x0), size[1] / (y1 - y0))
        self.cx, self.cy = (x0 + x1) / 2, (y0 + y1) / 2

    def __call__(self, x: float, y: float) -> tuple[float, float]:
        return (self.size[0] / 2 + (x - self.cx) * self.scale,
                self.size[1] / 2 - (y - self.cy) * self.scale)


def bounds(points: list, pad: float) -> tuple[float, float, float, float]:
    xs, ys = zip(*points)
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def base_map(view: View, roads: tuple[list, list], scale: int = 2) -> Image.Image:
    """Yollar bir kez çizilir; `scale` katı büyük çizip küçültmek çizgileri yumuşatır."""
    image = Image.new("RGB", (view.size[0] * scale, view.size[1] * scale), WHITE)
    draw = ImageDraw.Draw(image)
    main, other = roads
    for shapes, color, width in ((other, ROAD, 2), (main, ROAD_MAIN, 4)):
        for shape in shapes:
            draw.line([(px * scale, py * scale) for px, py in (view(*p) for p in shape)],
                      fill=color, width=width * scale, joint="curve")
    return image.resize(view.size, Image.LANCZOS)


def dot(draw: ImageDraw.ImageDraw, at: tuple[float, float], radius: float, fill: str, outline: str | None = WHITE):
    x, y = at
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill, outline=outline)


def square(draw: ImageDraw.ImageDraw, at: tuple[float, float], half: float, fill: str):
    """Işık kare, araç yuvarlak çizilir; kırmızı ışık duran araçla karışmaz."""
    x, y = at
    draw.rectangle((x - half, y - half, x + half, y + half), fill=fill, outline=TEXT)


def centered(draw: ImageDraw.ImageDraw, x: float, y: float, text: str, size: int, fill=TEXT, bold=False):
    draw.text((x, y), text, font=font(size, bold), fill=fill, anchor="ma")


def canvas(height: int, title: str, speed: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """Ortak çerçeve: üstte başlık ve hız çarpanı, altta sentetik talep notu."""
    image = Image.new("RGB", (WIDTH, height), WHITE)
    draw = ImageDraw.Draw(image)
    draw.text((16, 14), title, font=font(30, True), fill=TEXT)
    draw.text((WIDTH - 16, 14), f"{speed}x", font=font(30, True), fill=PURPLE, anchor="ra")
    centered(draw, WIDTH / 2, height - 34, NOTE, 21, MUTED)
    return image, draw


def save_gif(frames: list[Image.Image], target: Path, hold_ms: int = 1500) -> None:
    """Tek ortak palet ve titreşimsiz renk: dosya küçük kalır, zemin kıpırdamaz."""
    picks = frames[:: max(1, len(frames) // 8)] + [frames[-1]]
    sheet = Image.new("RGB", (frames[0].width, frames[0].height * len(picks)))
    for index, frame in enumerate(picks):
        sheet.paste(frame, (0, index * frames[0].height))
    palette = sheet.quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    indexed = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    durations = [1000 // FPS] * len(indexed)
    durations[-1] += hold_ms  # son durum okunabilsin
    target.parent.mkdir(parents=True, exist_ok=True)
    indexed[0].save(target, save_all=True, append_images=indexed[1:], duration=durations,
                    loop=0, optimize=True, disposal=1)
    size = target.stat().st_size
    if size > MAX_BYTES:
        raise ValueError(f"{target} {size / 1e6:.1f} MB; sınır 5 MB.")
    print(f"{target}: {sum(durations) / 1000:.1f} s, {size / 1e6:.1f} MB", flush=True)


def sumo_run(scenario, route_files: list[Path], seconds: list[int], grab, controller=None, extra=()):
    """Koşuyu saniye saniye yürütür; istenen anlarda grab(bağlantı, saniye) sonucunu toplar."""
    traci, _, binary = load_sumo()
    traci.start([binary, "--net-file", str(scenario.network),
                 "--route-files", ",".join(map(str, route_files)), "--seed", str(scenario.run.seed),
                 "--time-to-teleport", "-1", "--collision.action", "warn", "--no-step-log", "--no-warnings",
                 *extra], label="gif", stdout=subprocess.DEVNULL)
    connection = traci.getConnection("gif")
    wanted, grabbed = set(seconds), []
    try:
        control = controller(connection) if controller else None
        for second in range(1, max(wanted) + 1):
            connection.simulationStep()
            if control:
                control.step(second)
            if second in wanted:
                grabbed.append(grab(connection, second))
    finally:
        connection.close()
    return grabbed


def vehicle_states(connection, skip=()) -> list[tuple]:
    api = connection.vehicle
    return [(*api.getPosition(v), api.getSpeed(v) < 0.1, api.getWaitingTime(v))
            for v in api.getIDList() if v not in skip]


def network_of(scenario):
    _, sumolib, _ = load_sumo()
    return sumolib.net.readNet(str(scenario.network), withInternal=False)


# --- Sabit ışık ve akıllı ışık yan yana ---------------------------------------

SIGNAL_PROFILE, SIGNAL_SEED = "morning", 1
SIGNAL_START, SIGNAL_STEP, SIGNAL_FRAMES = 300, 2, 120
# B grubu: birbirine yakın dört araç kavşağı ışığı (docs/asama-3-kavsak-listesi.md).
SIGNAL_FOCUS = ("signal_4360031770", "signal_4364549740", "signal_6581323106", "signal_6583702190")


def signals_gif(target: Path) -> None:
    scenario = with_profile(load_scenario(DEFAULT_SIGNALS), SIGNAL_PROFILE, SIGNAL_SEED)
    net = network_of(scenario)
    lights = controlled_lights(analyze_net(scenario.network))
    routes = WORK / "isik.rou.xml"
    generate_routes(net, scenario, routes)
    seconds = [SIGNAL_START + SIGNAL_STEP * i for i in range(SIGNAL_FRAMES)]
    heads = [(light, index, net.getLane(links[0][0]).getShape()[-1])
             for light in lights for index, links in enumerate(net_links(scenario, light)) if links]

    def grab(connection, second):
        states = {light: connection.trafficlight.getRedYellowGreenState(light) for light in lights}
        return second, vehicle_states(connection), states

    runs = [sumo_run(scenario, [routes], seconds, grab, controller)
            for controller in (None, lambda c: QueueController(c, net, lights))]
    view = View(bounds([net.getNode(n).getCoord() for n in SIGNAL_FOCUS], 110), (352, 440))
    base = base_map(view, road_segments(scenario.network))
    frames = []
    for pair in zip(*runs):
        image, draw = canvas(690, "Aynı talep, aynı tohum", SIGNAL_STEP * FPS)
        for column, (label, (second, vehicles, states)) in enumerate(zip(("Sabit ışık", "Akıllı ışık"), pair)):
            panel = base.copy()
            paint = ImageDraw.Draw(panel)
            for light, index, at in heads:
                square(paint, view(*at), 4, LIGHT_COLORS.get(states[light][index], MUTED))
            for x, y, stopped, _ in vehicles:
                dot(paint, view(x, y), 5, STOPPED if stopped else MOVING)
            left = column * 368
            centered(draw, left + 176, 56, label, 30, bold=True)
            image.paste(panel, (left, 96))
            waiting = sum(v[3] for v in vehicles) / len(vehicles) if vehicles else 0.0
            centered(draw, left + 176, 540, f"{number(waiting)} s", 46, STOPPED, True)
        centered(draw, WIDTH / 2, 596, "Anlık bekleme: ağdaki araçların ortalaması", 23)
        centered(draw, WIDTH / 2, 624, f"simülasyon {pair[0][0]} s · kırmızı nokta: duran araç · kare: ışık", 21, MUTED)
        frames.append(image)
    save_gif(frames, target)


def net_links(scenario, light: str) -> list:
    """Işığın bağlantı sırasına göre (giriş şeridi, çıkış şeridi, iç şerit) listesi."""
    return _controlled_links(scenario.network)[light]


@lru_cache
def _controlled_links(network: Path) -> dict:
    traci, _, binary = load_sumo()
    traci.start([binary, "--net-file", str(network), "--no-step-log"], label="gif-links")
    connection = traci.getConnection("gif-links")
    try:
        api = connection.trafficlight
        return {light: api.getControlledLinks(light) for light in api.getIDList()}
    finally:
        connection.close()


GIFS = {"isik": (signals_gif, "gif-isik.gif")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("only", nargs="*", help=f"üretilecekler: {', '.join(GIFS)} (boşsa hepsi)")
    parser.add_argument("--images", type=Path, default=IMAGES)
    args = parser.parse_args(argv)
    unknown = set(args.only) - set(GIFS)
    if unknown:
        parser.error(f"bilinmeyen: {', '.join(sorted(unknown))}")
    WORK.mkdir(parents=True, exist_ok=True)
    try:
        for name in args.only or GIFS:
            build, filename = GIFS[name]
            build(args.images / filename)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
