"""Sinyal karşılaştırmasının grafiğini, özetini ve belgelerdeki tablosunu üretir.

Depo kökünden: python -m simulator.sumo.compare && python -m scripts.signal_report
"""

import argparse
import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from scripts.readme_images import (
    ATTRIBUTION, BLUE, GRID, MUTED, ORANGE, ROAD, SURFACE, SYNTHETIC, TEXT, _save, _write_json,
)

METRICS = (
    ("mean_waiting_s", "Araç başına ortalama bekleme (s)", False),
    ("mean_queue", "Ağda ortalama duran araç", False),
    ("arrived", "Varan araç", True),
    ("unfinished", "Yarım kalan yolculuk", False),
)
BASE = "sabit"
LABELS = {"sabit": "Sabit süreli", "kuyruk": "Kuyruğa göre", "rl": "Pekiştirmeli öğrenme"}
COLORS = {"sabit": BLUE, "kuyruk": ORANGE, "rl": "#00b894"}
START, END = "<!-- sinyal-tablosu:basla -->", "<!-- sinyal-tablosu:bitir -->"


def summarize(runs: list[dict]) -> dict:
    """Profil ve yöntem başına ortalama; sabit süreliye göre tohum tohum fark."""
    profiles = list(dict.fromkeys(r["profile"] for r in runs))
    methods = list(dict.fromkeys(r["method"] for r in runs))
    index = {(r["profile"], r["method"], r["seed"]): r for r in runs}
    seeds = sorted({r["seed"] for r in runs})
    summary = {}
    for profile in profiles:
        summary[profile] = {}
        for method in methods:
            rows = [index[profile, method, seed] for seed in seeds]
            entry = {key: round(mean(r[key] for r in rows), 2) for key, _, _ in METRICS}
            if method != BASE:
                entry["better_seeds"] = {
                    key: sum(
                        (row[key] - index[profile, BASE, row["seed"]][key]) * (1 if higher else -1) > 0
                        for row in rows
                    )
                    for key, _, higher in METRICS
                }
            summary[profile][method] = entry
    return {"seeds": len(seeds), "methods": methods, "profiles": summary}


def table(summary: dict) -> str:
    lines = [
        "| Profil | Yöntem | Bekleme (s) | Duran araç | Varan | Yarım kalan |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for profile, methods in summary["profiles"].items():
        for method, values in methods.items():
            cells = []
            for key, _, _ in METRICS:
                text = f"{values[key]:.1f}"
                if method != BASE and methods[BASE][key]:
                    text += f" ({100 * (values[key] / methods[BASE][key] - 1):+.0f}%)"
                cells.append(text)
            lines.append(f"| `{profile}` | {LABELS[method]} | {' | '.join(cells)} |")
    return "\n".join(lines)


def plot(runs: list[dict], summary: dict, caption: str, target: Path) -> None:
    profiles, methods = list(summary["profiles"]), summary["methods"]
    width = 0.8 / len(methods)
    fig, axes = plt.subplots(2, 2, figsize=(13, 8.6), facecolor=SURFACE)
    for ax, (key, title, higher) in zip(axes.flat, METRICS):
        for number, method in enumerate(methods):
            offset = (number - (len(methods) - 1) / 2) * width
            values = [summary["profiles"][p][method][key] for p in profiles]
            bars = ax.bar(
                [i + offset for i in range(len(profiles))], values, width=width - 0.02,
                color=COLORS[method], label=LABELS[method],
            )
            ax.bar_label(bars, fmt="%.0f" if max(values) >= 20 else "%.1f", fontsize=8, color=TEXT, padding=2)
            # Her tohum ayrı nokta: ortalamanın arkasındaki yayılım görünsün.
            for i, profile in enumerate(profiles):
                points = [r[key] for r in runs if r["profile"] == profile and r["method"] == method]
                ax.scatter([i + offset + 0.33 * width] * len(points), points, s=9, color=TEXT, alpha=0.45, zorder=3)
        ax.set_title(f"{title} ({'yüksek' if higher else 'düşük'} iyi)", color=TEXT, fontsize=11)
        ax.set_xticks(range(len(profiles)), profiles)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(ROAD)
        ax.tick_params(colors=MUTED, length=0, labelsize=9)
        ax.margins(y=0.12)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(methods), frameon=False)
    fig.suptitle("Işık kontrolü karşılaştırması", color=TEXT, fontsize=15, x=0.01, ha="left")
    fig.text(0.01, 0.012,
             f"{SYNTHETIC} Faz süreleri gerçek değildir.\n{caption} · {ATTRIBUTION}",
             color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    _save(fig, target)


def update_readme(readme: Path, content: str, start: str = START, end_marker: str = END) -> None:
    raw = readme.read_bytes()
    text = raw.decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    head, separator, rest = text.partition(start)
    _, end, tail = rest.partition(end_marker)
    if not separator or not end:
        raise ValueError(f"{readme} içinde tablo işaretleri yok.")
    block = f"{start}\n{content}\n{end_marker}".replace("\n", newline)
    readme.write_bytes((head + block + tail).encode("utf-8"))


def build(results: Path, images: Path, readmes: list[Path]) -> dict:
    data = json.loads(results.read_text(encoding="utf-8"))
    summary = summarize(data["runs"])
    caption = (
        f"{summary['seeds']} tohum ortalaması (noktalar tek tek tohumlar), {data['duration_seconds']} s, "
        f"{data['controlled_lights']} ışık, ağ {data['net_sha256'][:12]}"
    )
    images.mkdir(parents=True, exist_ok=True)
    plot(data["runs"], summary, caption, images / "sinyal-karsilastirma.png")
    _write_json(images / "sinyal-karsilastirma.json", {
        "uyari": SYNTHETIC, "atif": ATTRIBUTION, "net_sha256": data["net_sha256"],
        "duration_seconds": data["duration_seconds"], **summary,
    })
    for readme in readmes:
        update_readme(readme, table(summary))
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("build/signal-compare/results.json"))
    parser.add_argument("--images", type=Path, default=Path("docs/images"))
    parser.add_argument("--readme", type=Path, nargs="+",
                        default=[Path("README.md"), Path("docs/sonuclar.md")])
    args = parser.parse_args(argv)
    try:
        build(args.results, args.images, args.readme)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
