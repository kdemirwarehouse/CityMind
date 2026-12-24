"""Ring koşularının haritasını, grafiğini, özetini ve README tablosunu üretir.

Depo kökünden: python -m simulator.sumo.ring && python -m scripts.ring_report
"""

import argparse
import json
from math import dist
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

from scripts.readme_images import (
    ATTRIBUTION, BLUE, GRID, MUTED, ORANGE, ROAD, SURFACE, TEXT, _save, _write_json,
)
from scripts.signal_report import LABELS, update_readme
from simulator.sumo.ring_route import plan_route
from simulator.sumo.runtime import load_sumo

NOTICE = "Sefer sıklığı, yolcu talebi ve trafik sentetiktir; güzergâh resmi değildir."
START, END = "<!-- ring-tablosu:basla -->", "<!-- ring-tablosu:bitir -->"
COLORS = {"sabit": BLUE, "kuyruk": ORANGE}
METRICS = ("mean_wait_s", "mean_ride_s", "mean_tour_s", "buses_needed", "car_mean_waiting_s",
           "completed", "passengers")


def summarize(runs: list[dict]) -> dict:
    """Sıklık ve ışık yöntemi başına tohum ortalamaları."""
    summary = {}
    for headway in sorted({r["headway_min"] for r in runs}):
        summary[headway] = {}
        for method in dict.fromkeys(r["method"] for r in runs):
            rows = [r for r in runs if r["headway_min"] == headway and r["method"] == method]
            entry = {key: round(mean(r[key] for r in rows), 2) for key in METRICS
                     if all(r[key] is not None for r in rows)}
            entry["buses_needed"] = max(r["buses_needed"] or 0 for r in rows)
            entry["seeds"] = len(rows)
            summary[headway][method] = entry
    return summary


def table(summary: dict) -> str:
    lines = [
        "| Sefer sıklığı | Işık | Durakta bekleme (dk) | Araçta süre (dk) | Ring turu (dk) | Gereken araç |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for headway, methods in summary.items():
        for method, v in methods.items():
            lines.append(
                f"| {headway} dk'da bir | {LABELS[method]} | {v['mean_wait_s'] / 60:.1f} | "
                f"{v['mean_ride_s'] / 60:.1f} | {v['mean_tour_s'] / 60:.1f} | {v['buses_needed']} |"
            )
    return "\n".join(lines)


def merge_labels(points: list, near_m: float = 60) -> list:
    """Üst üste binecek durak numaralarını tek etikette birleştirir."""
    groups = []
    for number, point in enumerate(points, start=1):
        for group in groups:
            if dist(group[0], point) < near_m:
                group[1].append(str(number))
                break
        else:
            groups.append((point, [str(number)]))
    return [(point, "·".join(labels)) for point, labels in groups]


def plot_route(network: Path, plan: dict, target: Path) -> None:
    _, sumolib, _ = load_sumo()
    net = sumolib.net.readNet(str(network), withInternal=False)
    route = [net.getEdge(edge).getShape() for edge in plan["route"]]
    points = []
    for stop in plan["stops"]:
        lane = net.getLane(stop["lane"])
        offset = (stop["start"] + stop["end"]) / 2 * sumolib.geomhelper.polyLength(lane.getShape()) / lane.getLength()
        points.append(sumolib.geomhelper.positionAtShapeOffset(lane.getShape(), offset))
    xs, ys = zip(*(p for shape in route for p in shape))
    pad = 150
    fig, (ax, names) = plt.subplots(1, 2, figsize=(13, 7.4), facecolor=SURFACE,
                                    gridspec_kw={"width_ratios": (3.1, 1)})
    roads = [e.getShape() for e in net.getEdges(withInternal=False) if e.allows("passenger")]
    ax.add_collection(LineCollection(roads, colors=ROAD, linewidths=0.7))
    ax.add_collection(LineCollection(route, colors=BLUE, linewidths=2.6))
    numbers = {index + 1: stop["name"] for index, stop in enumerate(plan["stops"][:-1])}
    for (x, y), label in merge_labels(points[:-1]):
        ax.text(x, y, label, ha="center", va="center", fontsize=7, color=TEXT,
                bbox={"boxstyle": "round,pad=0.35", "facecolor": SURFACE, "edgecolor": TEXT})
    ax.set_xlim(min(xs) - pad, max(xs) + pad)
    ax.set_ylim(min(ys) - pad, max(ys) + pad)
    ax.set_aspect("equal")
    ax.axis("off")
    names.axis("off")
    names.text(0, 1, "\n".join(f"{n:>2}. {name}" for n, name in numbers.items()),
               va="top", fontsize=9, color=TEXT, linespacing=1.6)
    fig.suptitle(f"Modellenen kampüs ring hattı ({plan['length_m'] / 1000:.1f} km)",
                 color=TEXT, fontsize=15, x=0.01, ha="left")
    fig.text(0.01, 0.012, "Durak konumları OpenStreetMap'ten; aradaki yol en kısa yoldur, resmi güzergâh "
             f"değildir. {ATTRIBUTION}", color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    _save(fig, target)


def plot_results(summary: dict, caption: str, target: Path) -> None:
    headways = list(summary)
    panels = (
        ("mean_wait_s", 60, "Yolcunun durakta beklemesi (dk)"),
        ("mean_tour_s", 60, "Ring tur süresi (dk)"),
        ("car_mean_waiting_s", 1, "Diğer araçların ışıkta beklemesi (s)"),
    )
    methods = list(summary[headways[0]])
    width = 0.8 / len(methods)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.8), facecolor=SURFACE)
    for ax, (key, divisor, title) in zip(axes, panels):
        for number, method in enumerate(methods):
            offset = (number - (len(methods) - 1) / 2) * width
            values = [summary[h][method][key] / divisor for h in headways]
            bars = ax.bar([i + offset for i in range(len(headways))], values, width=width - 0.02,
                          color=COLORS[method], label=LABELS[method])
            ax.bar_label(bars, fmt="%.1f", fontsize=8, color=TEXT, padding=2)
        ax.set_title(title, color=TEXT, fontsize=10)
        ax.set_xticks(range(len(headways)), [f"{h} dk'da bir" for h in headways])
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(ROAD)
        ax.tick_params(colors=MUTED, length=0, labelsize=9)
        ax.margins(y=0.12)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(methods), frameon=False, title="Işık")
    fig.suptitle("Ring sefer sıklığı ve ışık kontrolü", color=TEXT, fontsize=15, x=0.01, ha="left")
    fig.text(0.01, 0.015, f"{NOTICE}\n{caption} · {ATTRIBUTION}", color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.1, 1, 0.9))
    _save(fig, target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("build/ring/results.json"))
    parser.add_argument("--network", type=Path, default=Path("build/firat-v2/map.net.xml"))
    parser.add_argument("--images", type=Path, default=Path("docs/images"))
    parser.add_argument("--readme", type=Path, default=Path("docs/sonuclar.md"))
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.results.read_text(encoding="utf-8"))
        stuck = sum(r["stuck_buses"] > 0 for r in data["runs"])
        if stuck:
            raise ValueError(f"{stuck} koşuda otobüs kilitlenmiş; sonuçlar yayımlanmaz.")
        summary = summarize(data["runs"])
        seeds = next(iter(next(iter(summary.values())).values()))["seeds"]
        args.images.mkdir(parents=True, exist_ok=True)
        plot_route(args.network, plan_route(args.network), args.images / "ring-hatti.png")
        plot_results(summary, f"{seeds} tohum ortalaması, {data['duration_seconds']} s, "
                     f"ağ {data['net_sha256'][:12]}", args.images / "ring-sonuclari.png")
        _write_json(args.images / "ring-ozeti.json", {
            "uyari": NOTICE, "atif": ATTRIBUTION, "net_sha256": data["net_sha256"],
            "duraklar": data["route"]["stops"], "uzunluk_m": data["route"]["length_m"],
            "sonuclar": summary,
        })
        update_readme(args.readme, table(summary), START, END)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
