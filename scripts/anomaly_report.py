"""Anomali ölçümünün grafiğini, özetini ve belgelerdeki tablosunu üretir.

Depo kökünden: python -m scripts.anomaly_report
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from scripts.anomaly_quality import SEEDS, TICKS, detect, measure
from scripts.readme_images import BLUE, GRID, MUTED, ORANGE, ROAD, SURFACE, TEXT, _save, _write_json
from scripts.signal_report import update_readme

RATE = 0.05
NOTICE = "Sensör verisi ve anomaliler sentetiktir (CityMind simülatörü); gerçek ölçüm değildir."
START, END = "<!-- anomali-tablosu:basla -->", "<!-- anomali-tablosu:bitir -->"
# (anahtar, açıklama, renk, işaret)
KINDS = (
    ("yakalanan", "Yakalanan anomali", BLUE, "o"),
    ("kacan", "Kaçan anomali", ORANGE, "X"),
    ("yanlis", "Yanlış alarm", TEXT, "^"),
)


def classify(event: dict, alarmed: set) -> str | None:
    """Normal ve alarmsız olay için None döner."""
    detected = event["event_id"] in alarmed
    if event["is_injected_anomaly"]:
        return "yakalanan" if detected else "kacan"
    return "yanlis" if detected else None


def summarize() -> dict:
    return {
        "uyari": NOTICE, "seeds": list(SEEDS), "ticks": TICKS,
        "rates": [{"anomaly_rate": rate, **measure(rate)} for rate in (RATE, 0.0)],
    }


def table(summary: dict) -> str:
    lines = [
        "| Eklenen anomali | Olay | Yakalanan | Yanlış alarm |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in summary["rates"]:
        normal = row["events"] - row["injected"]
        caught = "–"
        if row["injected"]:
            caught = (f"{row['detected_injected']}/{row['injected']} "
                      f"(%{100 * row['detected_injected'] / row['injected']:.0f})")
        label = f"olayların %{100 * row['anomaly_rate']:.0f}'i" if row["anomaly_rate"] else "yok"
        lines.append(f"| {label} | {row['events']} | {caught} | "
                     f"{row['false_alarms']}/{normal} (%{100 * row['false_alarms'] / normal:.1f}) |")
    return "\n".join(lines)


def plot(target: Path) -> None:
    runs = {seed: detect(RATE, seed) for seed in SEEDS}
    events, alarmed = runs[SEEDS[0]]
    sensors = sorted({e["sensor_id"] for e in events})
    ticks = {stamp: i for i, stamp in enumerate(sorted({e["timestamp"] for e in events}))}
    hours = 24 / TICKS
    start_hour = 9  # ölçüm 09:00 UTC'de başlar

    fig, (timeline, totals) = plt.subplots(
        1, 2, figsize=(13, 6), width_ratios=(3, 1), facecolor=SURFACE
    )
    for key, label, color, marker in KINDS:
        chosen = [e for e in events if classify(e, alarmed) == key]
        timeline.scatter(
            [start_hour + ticks[e["timestamp"]] * hours for e in chosen],
            [sensors.index(e["sensor_id"]) for e in chosen],
            s=55, color=color, marker=marker, label=label, zorder=3,
        )
    timeline.set_yticks(range(len(sensors)), sensors)
    timeline.set_ylim(len(sensors) - 0.5, -0.5)
    marks = range(start_hour, start_hour + 25, 3)
    timeline.set_xticks(marks, [f"{h % 24:02d}:00" for h in marks])
    timeline.set_title(f"Bir günlük akış, her sensör (tohum {SEEDS[0]})", color=TEXT, fontsize=11)
    timeline.grid(axis="y", color=GRID, linewidth=0.8)

    counts = {
        key: [sum(classify(e, a) == key for e in ev) for ev, a in runs.values()] for key, *_ in KINDS
    }
    for number, (key, _, color, _) in enumerate(KINDS):
        bars = totals.bar(
            [i + (number - 1) * 0.27 for i in range(len(SEEDS))], counts[key], width=0.25, color=color
        )
        totals.bar_label(bars, fontsize=8, color=TEXT, padding=2)
    totals.set_xticks(range(len(SEEDS)), [str(seed) for seed in SEEDS])
    totals.set_title("Tohum başına sayılar", color=TEXT, fontsize=11)
    totals.set_xlabel("tohum", color=MUTED)
    totals.margins(y=0.1)

    for ax in (timeline, totals):
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(ROAD)
        ax.tick_params(colors=MUTED, length=0, labelsize=9)
    handles, labels = timeline.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=len(KINDS), frameon=False)
    fig.suptitle("Anomali tespiti", color=TEXT, fontsize=15, x=0.01, ha="left")
    fig.text(0.01, 0.012, f"{NOTICE}\nOlayların %{100 * RATE:.0f}'ine anomali eklendi.",
             color=MUTED, fontsize=9)
    fig.tight_layout(rect=(0, 0.07, 1, 0.93))
    _save(fig, target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, default=Path("docs/images"))
    parser.add_argument("--readme", type=Path, nargs="+",
                        default=[Path("README.md"), Path("docs/sonuclar.md")])
    args = parser.parse_args(argv)
    try:
        args.images.mkdir(parents=True, exist_ok=True)
        summary = summarize()
        plot(args.images / "anomali.png")
        _write_json(args.images / "anomali-ozeti.json", summary)
        for readme in args.readme:
            update_readme(readme, table(summary), START, END)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
