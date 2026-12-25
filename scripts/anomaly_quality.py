"""Alım akışındaki dedektörü simülatörün enjeksiyon etiketleriyle karşılaştırır.

Depo kökünden: python -m scripts.anomaly_quality
"""

from backend.schemas import TelemetryEvent
from backend.store import TelemetryStore
from simulator.config import SimulationConfig
from simulator.generators import TelemetrySimulator

# Dedektör ayarları tohum 1 ve 2 ile seçildi (ADR-0006); ölçüm başka tohumlarla yapılır.
SEEDS = (11, 12, 13, 14, 15)
TICKS = 96  # 15 dakikalık sanal adımlarla bir gün


def detect(anomaly_rate: float, seed: int, ticks: int = TICKS) -> tuple[list[dict], set[str]]:
    """Bir tohumun olaylarını alım akışından geçirir; olayları ve alarm alan kimlikleri döndürür."""
    store = TelemetryStore(max_anomalies=100_000)
    config = SimulationConfig(
        seed=seed, interval=0, anomaly_rate=anomaly_rate, start_timestamp="2026-12-20T09:00:00Z"
    )
    events = [event for tick in TelemetrySimulator(config).iter_ticks(ticks=ticks) for event in tick]
    for event in events:
        store.add_telemetry(TelemetryEvent(**event))
    return events, {record.event_id for record in store.get_anomalies(limit=100_000)}


def measure(anomaly_rate: float, seeds=SEEDS, ticks: int = TICKS) -> dict[str, int]:
    """Olay düzeyinde sayar: enjekte edilen/edilmeyen olay alarm aldı mı?"""
    counts = {"events": 0, "injected": 0, "detected_injected": 0, "false_alarms": 0}
    for seed in seeds:
        events, alarmed = detect(anomaly_rate, seed, ticks)
        for event in events:
            injected, detected = event["is_injected_anomaly"], event["event_id"] in alarmed
            counts["events"] += 1
            counts["injected"] += injected
            counts["detected_injected"] += injected and detected
            counts["false_alarms"] += detected and not injected
    return counts


def main() -> None:
    print("Sentetik veri, tohumlar", SEEDS, f"her biri {TICKS} adım")
    for rate in (0.05, 0.0):
        counts = measure(rate)
        normal = counts["events"] - counts["injected"]
        print(
            f"enjeksiyon oranı {rate}: {counts['events']} olay, "
            f"yakalanan {counts['detected_injected']}/{counts['injected']}, "
            f"yanlış alarm {counts['false_alarms']}/{normal} (%{100 * counts['false_alarms'] / normal:.1f})"
        )


if __name__ == "__main__":
    main()
