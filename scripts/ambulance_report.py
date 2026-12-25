"""Ambulans koşularının grafiğini, özetini ve belgelerdeki tablosunu üretir.

Depo kökünden: python -m simulator.sumo.ambulance && python -m scripts.ambulance_report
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
from scripts.signal_report import update_readme

START, END = "<!-- ambulans-tablosu:basla -->", "<!-- ambulans-tablosu:bitir -->"
METHODS = {"kapali": "Kapalı", "acik": "Açık"}
COLORS = {"kapali": BLUE, "acik": ORANGE}
METRICS = (
    ("ambulance_s", "Ambulansın varış süresi (s)"),
    ("ambulance_waiting_s", "Ambulansın beklemesi (s)"),
    ("others_waiting_s", "Diğer araçların ortalama beklemesi (s)"),
    ("mean_queue", "Ağda ortalama duran araç"),
    ("others_arrived", "Varan diğer araç"),
)


def summarize(runs: list[dict]) -> dict:
    """Profil başına iki durumun ortalaması ve tohum tohum farklar."""
    index = {(r["profile"], r["method"], r["seed"]): r for r in runs}
    profiles = list(dict.fromkeys(r["profile"] for r in runs))
    seeds = sorted({r["seed"] for r in runs})
    summary = {}
    for profile in profiles:
        # Ambulans iki durumun birinde varamadıysa o tohum ambulans ölçütlerine iki durumda da girmez.
        arrived = [s for s in seeds if all(index[profile, m, s]["ambulance_s"] is not None for m in METHODS)]
        if not arrived:
            raise ValueError(f"{profile}: ambulans hiçbir tohumda varamadı.")
        used = {key: arrived if key.startswith("ambulance") else seeds for key, _ in METRICS}
        entry = {
            method: {key: round(mean(index[profile, method, s][key] for s in used[key]), 2) for key, _ in METRICS}
            for method in METHODS
        }
        entry["not_arrived"] = {
            m: [s for s in seeds if index[profile, m, s]["ambulance_s"] is None] for m in METHODS
        }
        for key in ("ambulance_s", "others_waiting_s"):
            deltas = [index[profile, "acik", s][key] - index[profile, "kapali", s][key] for s in used[key]]
            entry[f"{key}_seeds"] = {
                "better": sum(d < 0 for d in deltas), "same": sum(d == 0 for d in deltas),
                "worse": sum(d > 0 for d in deltas), "worst": round(max(deltas), 2),
            }
        summary[profile] = entry
    return {"seeds": len(seeds), "profiles": summary}


def missing_notes(summary: dict) -> list[str]:
    notes = []
    for profile, entry in summary["profiles"].items():
        for method, seeds in entry["not_arrived"].items():
            if seeds:
                notes.append(f"`{profile}`, ışık {METHODS[method].lower()}: tohum {', '.join(map(str, seeds))} "
                             "ambulans 900 s içinde varamadı; ambulans ortalamalarına girmedi.")
    return [line for note in notes for line in ("", note)]


def sweep_table(summary: dict) -> str:
    lines = [
        "| Profil | Varış, kapalı (s) | Varış, açık (s) | Ambulans hızlandı / aynı / yavaşladı "
        "| Diğer araç beklemesi, kapalı → açık (s) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for profile, entry in summary["profiles"].items():
        off, on, a = entry["kapali"], entry["acik"], entry["ambulance_s_seeds"]
        lines.append(
            f"| `{profile}` | {off['ambulance_s']:.1f} | {on['ambulance_s']:.1f} "
            f"({100 * (on['ambulance_s'] / off['ambulance_s'] - 1):+.0f}%) | "
            f"{a['better']} / {a['same']} / {a['worse']} | "
            f"{off['others_waiting_s']:.1f} → {on['others_waiting_s']:.1f} |")
    return "\n".join(lines + missing_notes(summary))


def table(summary: dict) -> str:
    lines = [
        "| Profil | Akıllı ışık | Ambulans varışı (s) | Ambulans beklemesi (s) "
        "| Diğer araçların beklemesi (s) | Duran araç | Varan diğer araç |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for profile, entry in summary["profiles"].items():
        for method, label in METHODS.items():
            cells = []
            for key, _ in METRICS:
                value, base = entry[method][key], entry["kapali"][key]
                text = f"{value:.1f}"
                if method == "acik" and base:
                    text += f" ({100 * (value / base - 1):+.0f}%)"
                cells.append(text)
            lines.append(f"| `{profile}` | {label} | {' | '.join(cells)} |")
    lines += [
        "",
        f"Tohum tohum ({summary['seeds']} tohum), ışık açıkken kapalıya göre:",
        "",
        "| Profil | Ambulans hızlandı / aynı / yavaşladı | Diğerleri az / aynı / çok bekledi "
        "| Diğerlerinde en kötü tohum (s) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for profile, entry in summary["profiles"].items():
        a, o = entry["ambulance_s_seeds"], entry["others_waiting_s_seeds"]
        lines.append(f"| `{profile}` | {a['better']} / {a['same']} / {a['worse']} | "
                     f"{o['better']} / {o['same']} / {o['worse']} | {o['worst']:+.1f} |")
    lines += missing_notes(summary)
    if "sweep" in summary:
        lines += ["", "Kalkış anı taraması (sonradan eklendi): ambulans her tohumda 9 s daha geç çıkar.", "",
                  sweep_table(summary["sweep"])]
    return "\n".join(lines)


def plot(runs: list[dict], summary: dict, caption: str, target: Path) -> None:
    profiles = list(summary["profiles"])
    panels = (METRICS[0], METRICS[2])
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4), facecolor=SURFACE)
    width = 0.4
    for ax, (key, title) in zip(axes, panels):
        for number, (method, label) in enumerate(METHODS.items()):
            offset = (number - 0.5) * width
            values = [summary["profiles"][p][method][key] for p in profiles]
            bars = ax.bar([i + offset for i in range(len(profiles))], values, width=width - 0.02,
                          color=COLORS[method], label=f"Akıllı ışık {label.lower()}")
            ax.bar_label(bars, fmt="%.0f" if max(values) >= 100 else "%.1f", fontsize=8, color=TEXT, padding=2)
            for i, profile in enumerate(profiles):
                points = [r[key] for r in runs if r["profile"] == profile and r["method"] == method]
                ax.scatter([i + offset + 0.13] * len(points), points, s=9, color=TEXT, alpha=0.45, zorder=3)
        ax.set_title(f"{title} (düşük iyi)", color=TEXT, fontsize=11)
        ax.set_xticks(range(len(profiles)), profiles)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(ROAD)
        ax.tick_params(colors=MUTED, length=0, labelsize=9)
        ax.margins(y=0.12)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=2, frameon=False)
    fig.suptitle("Ambulansa yeşil öncelik", color=TEXT, fontsize=15, x=0.01, ha="left")
    fig.text(0.01, 0.015,
             f"{SYNTHETIC} Faz süreleri gerçek değildir; ışıklar sahada doğrulanmadı.\n{caption} · {ATTRIBUTION}",
             color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.09, 1, 0.92))
    _save(fig, target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("build/ambulance/results.json"))
    parser.add_argument("--sweep", type=Path, default=Path("build/ambulance/kalkis-taramasi/results.json"))
    parser.add_argument("--images", type=Path, default=Path("docs/images"))
    parser.add_argument("--readme", type=Path, nargs="+", default=[Path("docs/sonuclar.md")])
    parser.add_argument("--recording", type=Path, default=Path("dashboard/data/ambulans.json"))
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.results.read_text(encoding="utf-8"))
        summary = summarize(data["runs"])
        sweep = json.loads(args.sweep.read_text(encoding="utf-8"))
        if sweep["net_sha256"] != data["net_sha256"]:
            raise ValueError("Tarama farklı bir ağla üretilmiş.")
        summary["sweep"] = summarize(sweep["runs"])
        caption = (f"{summary['seeds']} tohum ortalaması (noktalar tek tek tohumlar), "
                   f"{data['duration_seconds']} s, ağ {data['net_sha256'][:12]}")
        args.images.mkdir(parents=True, exist_ok=True)
        plot(data["runs"], summary, caption, args.images / "ambulans.png")
        _write_json(args.images / "ambulans-ozeti.json", {
            "uyari": SYNTHETIC, "atif": ATTRIBUTION, "net_sha256": data["net_sha256"],
            "ambulans": data["ambulance"], **summary,
        })
        for readme in args.readme:
            update_readme(readme, table(summary), START, END)
        # Ekran, kayıtlı tek koşunun yanında aynı profilin tohum ortalamasını da gösterir.
        recording = json.loads(args.recording.read_text(encoding="utf-8"))
        recording["seeds"] = summary["seeds"]
        recording["average"] = {m: summary["profiles"][recording["profile"]][m] for m in METHODS}
        args.recording.write_text(json.dumps(recording, ensure_ascii=False, separators=(",", ":")) + "\n",
                                  encoding="utf-8", newline="\n")
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
