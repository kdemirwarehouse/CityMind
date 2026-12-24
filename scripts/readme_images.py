"""README görsellerini hazır SUMO ağından ve gerçek koşu çıktılarından üretir.

Depo kökünden: python -m scripts.readme_images
"""

import argparse
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from simulator.sumo.analysis import analyze_net
from simulator.sumo.run import run
from simulator.sumo.runtime import load_sumo
from simulator.sumo.scenario import DEFAULT_SCENARIO, load_scenario

# Talep yoğunluğu artan sırada.
PROFILES = ("low", "normal", "evening", "morning")
METRICS = (
    ("active_vehicles", "Ağdaki araç sayısı"),
    ("queue_vehicles", "Kuyruktaki araç sayısı"),
    ("avg_waiting_seconds", "Ortalama bekleme (s)"),
)
ATTRIBUTION = "© OpenStreetMap contributors"
SYNTHETIC = "Trafik talebi sentetiktir; gözlenen kampüs trafiğini göstermez."
CAMPUS_NAME = "Fırat Üniversitesi"

SURFACE, TEXT, MUTED = "#ffffff", "#191919", "#666666"
GRID, ROAD, ROAD_MAIN = "#e6e6e6", "#c4c4c4", "#8a8a8a"
BLUE, ORANGE, CAMPUS = "#257de0", "#f47230", "#e3efe9"
MAIN_ROADS = ("highway.trunk", "highway.primary", "highway.secondary")


@dataclass(frozen=True)
class Signal:
    label: str
    junction_id: str
    x: float
    y: float
    kind: str  # "kavsak" veya "yaya"


def read_kpi(path: Path) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if not rows:
        raise ValueError(f"KPI dosyası boş: {path}")
    return rows


def summarize(rows: list[dict]) -> dict:
    """Grafiklerin dayandığı sayılar. Bekleme ölçülemeyen örnekler atlanır."""
    last = rows[-1]
    waits = [row["avg_waiting_seconds"] for row in rows if row["avg_waiting_seconds"] is not None]
    return {
        "duration_seconds": last["elapsed_seconds"],
        "planned_trips": last["arrived_vehicles"] + last["unfinished_trips"],
        "arrived_vehicles": last["arrived_vehicles"],
        "unfinished_trips": last["unfinished_trips"],
        "max_active_vehicles": max(row["active_vehicles"] for row in rows),
        "max_queue_vehicles": max(row["queue_vehicles"] for row in rows),
        "max_avg_waiting_seconds": max(waits, default=None),
    }


def routes_through_signals(network: Path, routes: Path, junction_ids: set[str]) -> int:
    """Rota üzerinde (son parçanın ucu hariç) ışıklı bir noktadan geçen araçları sayar."""
    ends = {e.get("id"): e.get("to") for e in ET.parse(network).getroot().iterfind("edge")}
    return sum(
        any(ends[edge] in junction_ids for edge in route.get("edges").split()[:-1])
        for route in ET.parse(routes).getroot().iterfind("vehicle/route")
    )


def run_profiles(network: Path, runs: Path) -> dict[str, Path]:
    """Varsayılan senaryoyu yalnızca talep profilini değiştirerek koşturur."""
    base = json.loads(DEFAULT_SCENARIO.read_text(encoding="utf-8"))
    runs.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for profile in PROFILES:
        scenario = runs / f"{profile}.json"
        scenario.write_text(
            json.dumps({**base, "network": network.as_posix(), "demand": {"profile": profile}}, indent=2),
            encoding="utf-8",
        )
        output = runs / profile
        # Yalnızca önceki bir koşunun çıktısını sil.
        if (output / "manifest.json").is_file():
            shutil.rmtree(output)
        run(load_scenario(scenario), output)
        outputs[profile] = output
    return outputs


def plot_profiles(
    series: dict[str, list[dict]], through: dict[str, int], caption: str, target: Path
) -> None:
    fig, axes = plt.subplots(
        len(METRICS), len(series), figsize=(13, 8.2), sharex=True, sharey="row", squeeze=False,
        facecolor=SURFACE,
    )
    for column, (profile, rows) in enumerate(series.items()):
        planned = summarize(rows)["planned_trips"]
        elapsed = [row["elapsed_seconds"] for row in rows]
        axes[0][column].set_title(f"{profile} · {planned} planlı araç", color=TEXT, fontsize=12)
        for line, (key, title) in enumerate(METRICS):
            ax = axes[line][column]
            values = [float("nan") if row[key] is None else row[key] for row in rows]
            ax.plot(elapsed, values, color=BLUE, linewidth=2, marker="o", markersize=3.5)
            ax.grid(axis="y", color=GRID, linewidth=0.8)
            ax.set_axisbelow(True)
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.spines["bottom"].set_color(ROAD)
            ax.tick_params(colors=MUTED, length=0, labelsize=9)
            if key != "avg_waiting_seconds":
                ax.yaxis.set_major_locator(MaxNLocator(integer=True))
            finite = [(v, t) for t, v in zip(elapsed, values) if v == v]
            if finite and not any(v for v, _ in finite):
                ax.text(0.5, 0.5, "Bütün örneklerde 0", transform=ax.transAxes, ha="center",
                        va="center", color=MUTED, fontsize=10)
            elif finite:
                peak, moment = max(finite, key=lambda item: item[0])
                ax.annotate(
                    f"en çok {peak:.3g}", (moment, peak), textcoords="offset points", xytext=(0, 6),
                    ha="center", color=TEXT, fontsize=9,
                )
            if column == 0:
                ax.set_ylabel(title, color=TEXT)
            if line == len(METRICS) - 1:
                ax.set_xlabel("Simülasyon süresi (s)", color=MUTED)
    for row_axes in axes:
        top = row_axes[0].get_ylim()[1]
        row_axes[0].set_ylim(bottom=min(0, -0.04 * top), top=max(1, top * 1.2))
    fig.suptitle("Dört talep profilinde trafik göstergeleri", color=TEXT, fontsize=15, x=0.01, ha="left")
    passing = ", ".join(f"{profile} {count}" for profile, count in through.items())
    fig.text(0.01, 0.012,
             f"{SYNTHETIC}\nRotası ışıklı bir noktadan geçen araç sayısı: {passing}.\n{caption} · {ATTRIBUTION}",
             color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.08, 1, 0.96))
    _save(fig, target)


def signal_list(network: Path) -> list[Signal]:
    """Araç kavşağı ışıklarını kuzeyden güneye, yaya geçidi ışıklarını ayrı numaralar."""
    root = ET.parse(network).getroot()
    junctions = {
        j.get("id"): (float(j.get("x")), float(j.get("y")))
        for j in root.iterfind("junction") if j.get("type", "").startswith("traffic_light")
    }
    vehicle = set(analyze_net(network)["signal_candidate_ids"])
    signals = []
    for prefix, kind, ids in (("K", "kavsak", vehicle), ("Y", "yaya", set(junctions) - vehicle)):
        ordered = sorted(ids, key=lambda i: (-junctions[i][1], junctions[i][0]))
        signals.extend(
            Signal(f"{prefix}{number}", i, *junctions[i], kind) for number, i in enumerate(ordered, 1)
        )
    return signals


def campus_outline(osm: Path) -> list[tuple[float, float]]:
    """OSM'deki üniversite alanının (lon, lat) sınırı. Yoksa boş liste."""
    root = ET.parse(osm).getroot()
    nodes = {n.get("id"): (float(n.get("lon")), float(n.get("lat"))) for n in root.iterfind("node")}
    for way in root.iterfind("way"):
        tags = {t.get("k"): t.get("v") for t in way.findall("tag")}
        if tags.get("amenity") == "university" and tags.get("name") == CAMPUS_NAME:
            return [nodes[nd.get("ref")] for nd in way.findall("nd") if nd.get("ref") in nodes]
    return []


def convert_points(
    network: Path, points: list[tuple[float, float]], from_geo: bool
) -> list[tuple[float, float]]:
    """SUMO'nun kendi projeksiyonuyla (lon, lat) ve ağ koordinatı arasında dönüştürür."""
    if not points:
        return []
    traci, _, binary = load_sumo()
    traci.start([binary, "--net-file", str(network), "--no-step-log"], label="readme")
    connection = traci.getConnection("readme")
    try:
        return [connection.simulation.convertGeo(x, y, from_geo) for x, y in points]
    finally:
        connection.close()


def road_segments(network: Path) -> tuple[list, list]:
    """Yol parçalarını ana yol ve diğer olarak ayırır."""
    main, other = [], []
    for edge in ET.parse(network).getroot().iterfind("edge"):
        if edge.get("function", "normal") != "normal":
            continue
        lane = edge.find("lane")
        shape = [tuple(map(float, point.split(",")[:2])) for point in lane.get("shape").split()]
        (main if edge.get("type", "").startswith(MAIN_ROADS) else other).append(shape)
    return main, other


def plot_map(network: Path, osm: Path, signals: list[Signal], target: Path) -> None:
    main, other = road_segments(network)
    campus = convert_points(network, campus_outline(osm), from_geo=True)
    fig, (full, zoom) = plt.subplots(
        1, 2, figsize=(15, 8), width_ratios=(1.35, 1), facecolor=SURFACE
    )
    vehicle = [s for s in signals if s.kind == "kavsak"]
    xs, ys = [s.x for s in signals], [s.y for s in signals]
    if campus:
        xs += [x for x, _ in campus]
        ys += [y for _, y in campus]
    for ax, labelled in ((full, False), (zoom, True)):
        if campus:
            ax.fill(*zip(*campus), color=CAMPUS, zorder=0)
        ax.add_collection(LineCollection(other, colors=ROAD, linewidths=0.6, zorder=1))
        ax.add_collection(LineCollection(main, colors=ROAD_MAIN, linewidths=1.6, zorder=2))
        for kind, color, marker in (("kavsak", BLUE, "o"), ("yaya", ORANGE, "s")):
            chosen = [s for s in signals if s.kind == kind]
            ax.scatter(
                [s.x for s in chosen], [s.y for s in chosen], s=55, color=color, marker=marker,
                edgecolors=SURFACE, linewidths=1.5, zorder=3,
            )
        ax.set_aspect("equal")
        ax.axis("off")
    full.autoscale_view()
    pad = 250
    zoom.set_xlim(min(xs) - pad, max(xs) + pad)
    zoom.set_ylim(min(ys) - pad, max(ys) + pad)
    full.add_patch(plt.Rectangle(
        (min(xs) - pad, min(ys) - pad), max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad,
        fill=False, edgecolor=TEXT, linewidth=1, zorder=4,
    ))
    _label_signals(zoom, vehicle)
    pedestrians = [s for s in signals if s.kind == "yaya"]
    if pedestrians:
        zoom.annotate(
            f"Y1–Y{len(pedestrians)}: yaya geçidi ışıkları", (pedestrians[0].x, pedestrians[0].y),
            textcoords="offset points", xytext=(-105, -30), color=TEXT, fontsize=9,
            arrowprops={"arrowstyle": "-", "color": MUTED, "linewidth": 0.8},
        )
    full.set_title("Pilot yol ağının tamamı", color=TEXT, fontsize=12)
    zoom.set_title("Işıkların ve kampüsün çevresi (çerçeve)", color=TEXT, fontsize=12)
    handles = [
        Line2D([], [], marker="o", color=BLUE, linestyle="", markersize=8,
               label=f"Işıklı araç kavşağı ({len(vehicle)})"),
        Line2D([], [], marker="s", color=ORANGE, linestyle="", markersize=8,
               label=f"Işıklı yaya geçidi ({len(pedestrians)})"),
        Line2D([], [], color=ROAD_MAIN, linewidth=2, label="Ana yol"),
        Line2D([], [], color=ROAD, linewidth=1.5, label="Diğer yol"),
    ]
    if campus:
        handles.append(plt.Rectangle((0, 0), 1, 1, color=CAMPUS, label=f"{CAMPUS_NAME} alanı (OSM)"))
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False, fontsize=10,
               bbox_to_anchor=(0.5, 0.045))
    fig.suptitle("Fırat Üniversitesi çevresi: yol ağı ve trafik ışıkları", color=TEXT, fontsize=15,
                 x=0.01, ha="left")
    fig.text(0.99, 0.012, ATTRIBUTION, color=MUTED, fontsize=10, ha="right")
    fig.text(0.01, 0.012, "Işık konumları SUMO ağından alınmıştır; sahada doğrulanmamıştır.",
             color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.09, 1, 0.95))
    _save(fig, target)


def _label_signals(ax, signals: list[Signal]) -> None:
    """Birbirine yakın ışıkların etiketlerini ortak merkezden dışarı doğru açar."""
    for signal in signals:
        near = [s for s in signals if abs(s.x - signal.x) < 250 and abs(s.y - signal.y) < 250]
        cx = sum(s.x for s in near) / len(near)
        cy = sum(s.y for s in near) / len(near)
        dx, dy = signal.x - cx, signal.y - cy
        length = (dx * dx + dy * dy) ** 0.5
        offset = (14 * dx / length, 14 * dy / length) if length > 1 else (10, 8)
        ax.annotate(
            signal.label, (signal.x, signal.y), textcoords="offset points", xytext=offset,
            ha="center", va="center", color=TEXT, fontsize=10, fontweight="bold", zorder=5,
        )


def _save(fig, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    # Sürüm üstbilgisi olmadan aynı girdiler aynı dosyayı üretir.
    fig.savefig(target, dpi=130, facecolor=SURFACE, metadata={"Software": None})
    plt.close(fig)


def _write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def build(network: Path, osm: Path, runs: Path, images: Path) -> None:
    for path in (network, osm):
        if not path.is_file():
            raise FileNotFoundError(f"{path} yok. README'deki ağ hazırlama adımlarını uygulayın.")
    images.mkdir(parents=True, exist_ok=True)
    signals = signal_list(network)
    plot_map(network, osm, signals, images / "harita.png")
    geo = convert_points(network, [(s.x, s.y) for s in signals], from_geo=False)
    _write_json(images / "sinyaller.json", [
        {"etiket": s.label, "tur": s.kind, "junction_id": s.junction_id,
         "lat": round(lat, 6), "lon": round(lon, 6)}
        for s, (lon, lat) in zip(signals, geo)
    ])

    outputs = run_profiles(network, runs)
    series = {profile: read_kpi(output / "kpi.jsonl") for profile, output in outputs.items()}
    manifest = json.loads((outputs[PROFILES[0]] / "manifest.json").read_text(encoding="utf-8"))
    settings = manifest["scenario"]
    caption = (
        f"Tohum {settings['run']['seed']}, {settings['run']['duration_seconds']} s, "
        f"{settings['sample_seconds']} s örnekleme, {manifest['sumo_version']}, "
        f"ağ {manifest['net_sha256'][:12]}"
    )
    junction_ids = {s.junction_id for s in signals}
    through = {
        profile: routes_through_signals(network, output / "routes.rou.xml", junction_ids)
        for profile, output in outputs.items()
    }
    plot_profiles(series, through, caption, images / "profiller.png")
    _write_json(images / "profil-ozeti.json", {
        "uyari": SYNTHETIC,
        "atif": ATTRIBUTION,
        "seed": settings["run"]["seed"],
        "sumo_version": manifest["sumo_version"],
        "net_sha256": manifest["net_sha256"],
        "profiller": {
            profile: {**summarize(rows), "routes_through_signals": through[profile]}
            for profile, rows in series.items()
        },
    })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", type=Path, default=Path("build/firat-v2/map.net.xml"))
    parser.add_argument("--osm", type=Path, default=Path("build/firat-v2/map.osm"))
    parser.add_argument("--runs", type=Path, default=Path("build/readme-runs"))
    parser.add_argument("--images", type=Path, default=Path("docs/images"))
    args = parser.parse_args(argv)
    try:
        build(args.network, args.osm, args.runs, args.images)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
