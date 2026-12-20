"""CityMind ML akış anomali tespiti çalıştırılabilir demo betiği (`python -m ml.demo`).

Normal trafik, hava kalitesi (PM2.5 / CO2 / AQI) ve enerji akışlarını simüle eder;
ardından ani sıçramalar ile bozuk (NaN/Inf) ölçümler enjekte ederek dedektörün
soğuk başlangıç, yanlış alarm önleme, pencere zehirlenmesi koruması ve anomali
yakalama davranışını özetler.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import sys
from typing import Any
import uuid

import numpy as np

from ml import AnomalyResult, DetectorConfig, StreamingAnomalyDetector


def _configure_utf8_stdout() -> None:
    """Windows konsollarında Türkçe karakterlerin sorunsuz yazdırılmasını sağlar."""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _make_event(
    *,
    rng_uuid_index: int,
    sensor_id: str,
    zone_id: str,
    sensor_type: str,
    timestamp: datetime,
    lat: float,
    lon: float,
    metrics: dict[str, Any],
    is_injected_anomaly: bool = False,
) -> dict[str, Any]:
    """`contracts/telemetry_schema.json` v1.0.0 uyumlu deterministik telemetri zarfı üretir."""
    deterministic_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"citymind-demo-{sensor_id}-{rng_uuid_index}"))
    return {
        "schema_version": "1.0.0",
        "event_id": deterministic_id,
        "sensor_id": sensor_id,
        "zone_id": zone_id,
        "sensor_type": sensor_type,
        "timestamp": timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "location": {"lat": lat, "lon": lon},
        "metrics": metrics,
        "is_injected_anomaly": is_injected_anomaly,
    }


def build_demo_stream(seed: int = 42, normal_steps: int = 20) -> list[dict[str, Any]]:
    """Trafik, hava kalitesi ve enerji için normal akış + ani sıçrama olayları oluşturur."""
    rng = np.random.default_rng(seed)

    def _normal_jitter(scale: float) -> float:
        return float(np.clip(rng.normal(0.0, 1.0), -2.0, 2.0) * scale)

    base_time = datetime(2026, 12, 20, 9, 0, 0, tzinfo=timezone.utc)
    events: list[dict[str, Any]] = []
    idx = 0

    for step in range(normal_steps):
        ts = base_time + timedelta(seconds=step * 10)

        # 1) Normal Trafik Akışı (Kadıköy)
        idx += 1
        events.append(
            _make_event(
                rng_uuid_index=idx,
                sensor_id="traffic-kadikoy-01",
                zone_id="zone-kadikoy",
                sensor_type="traffic",
                timestamp=ts,
                lat=40.9901,
                lon=29.0291,
                metrics={
                    "congestion_index": round(46.0 + _normal_jitter(2.2), 2),
                    "avg_speed_kmh": round(54.0 + _normal_jitter(2.5), 2),
                    "vehicle_count": int(round(95 + _normal_jitter(5.0))),
                },
            )
        )

        # 2) Normal Hava Kalitesi Akışı - PM2.5 & CO2 (Beşiktaş)
        idx += 1
        events.append(
            _make_event(
                rng_uuid_index=idx,
                sensor_id="air-besiktas-03",
                zone_id="zone-besiktas",
                sensor_type="air_quality",
                timestamp=ts,
                lat=41.0422,
                lon=29.0067,
                metrics={
                    "pm25_ug_m3": round(24.0 + _normal_jitter(1.5), 2),
                    "co2_ppm": round(425.0 + _normal_jitter(7.0), 2),
                    "aqi": int(round(68 + _normal_jitter(3.0))),
                },
            )
        )

        # 3) Normal Enerji Şebekesi Akışı (Şişli)
        idx += 1
        events.append(
            _make_event(
                rng_uuid_index=idx,
                sensor_id="energy-sisli-07",
                zone_id="zone-sisli",
                sensor_type="energy",
                timestamp=ts,
                lat=41.0602,
                lon=28.9877,
                metrics={
                    "load_kw": round(1120.0 + _normal_jitter(28.0), 2),
                    "voltage_v": round(230.0 + _normal_jitter(0.9), 2),
                    "renewable_ratio": round(0.32 + _normal_jitter(0.015), 4),
                },
            )
        )

    spike_ts = base_time + timedelta(seconds=normal_steps * 10)

    # Ani Trafik Sıkışıklığı Sıçraması ve Hız Çöküşü
    idx += 1
    events.append(
        _make_event(
            rng_uuid_index=idx,
            sensor_id="traffic-kadikoy-01",
            zone_id="zone-kadikoy",
            sensor_type="traffic",
            timestamp=spike_ts,
            lat=40.9901,
            lon=29.0291,
            metrics={
                "congestion_index": 96.4,
                "avg_speed_kmh": 11.5,
                "vehicle_count": 238,
            },
            is_injected_anomaly=True,
        )
    )

    # Ardışık 2. Trafik Sıçraması (Pencere zehirlenme korumasını doğrular)
    idx += 1
    events.append(
        _make_event(
            rng_uuid_index=idx,
            sensor_id="traffic-kadikoy-01",
            zone_id="zone-kadikoy",
            sensor_type="traffic",
            timestamp=spike_ts + timedelta(seconds=10),
            lat=40.9901,
            lon=29.0291,
            metrics={
                "congestion_index": 94.8,
                "avg_speed_kmh": 13.0,
                "vehicle_count": 229,
            },
            is_injected_anomaly=True,
        )
    )

    # Ani PM2.5 ve CO2 Kirlilik Sıçraması
    idx += 1
    events.append(
        _make_event(
            rng_uuid_index=idx,
            sensor_id="air-besiktas-03",
            zone_id="zone-besiktas",
            sensor_type="air_quality",
            timestamp=spike_ts,
            lat=41.0422,
            lon=29.0067,
            metrics={
                "pm25_ug_m3": 148.5,
                "co2_ppm": 980.0,
                "aqi": 215,
            },
            is_injected_anomaly=True,
        )
    )

    # Ani Enerji Yükü Sıçraması ve Gerilim Düşümü
    idx += 1
    events.append(
        _make_event(
            rng_uuid_index=idx,
            sensor_id="energy-sisli-07",
            zone_id="zone-sisli",
            sensor_type="energy",
            timestamp=spike_ts,
            lat=41.0602,
            lon=28.9877,
            metrics={
                "load_kw": 1965.0,
                "voltage_v": 196.4,
                "renewable_ratio": 0.31,
            },
            is_injected_anomaly=True,
        )
    )

    # Sayısal Güvenlik Kontrolü (NaN / Inf / None enjeksiyonu)
    idx += 1
    events.append(
        _make_event(
            rng_uuid_index=idx,
            sensor_id="air-besiktas-03",
            zone_id="zone-besiktas",
            sensor_type="air_quality",
            timestamp=spike_ts + timedelta(seconds=10),
            lat=41.0422,
            lon=29.0067,
            metrics={
                "pm25_ug_m3": float("nan"),
                "co2_ppm": float("inf"),
                "aqi": None,
            },
            is_injected_anomaly=False,
        )
    )

    return events


def run_demo() -> list[AnomalyResult]:
    """Demo akışını çalıştırır ve tespit özetini standart çıktıya yazdırır."""
    _configure_utf8_stdout()

    config = DetectorConfig(
        window_size=30,
        min_samples=10,
        z_threshold=3.0,
        mad_threshold=3.5,
    )
    detector = StreamingAnomalyDetector(config=config)
    events = build_demo_stream(seed=42, normal_steps=20)

    normal_events = [e for e in events if not e["is_injected_anomaly"]]
    spike_events = [e for e in events if e["is_injected_anomaly"]]

    all_results: list[AnomalyResult] = []
    false_alarms = 0

    for event in events:
        event_results = detector.evaluate_event(event)
        all_results.extend(event_results)
        if not event["is_injected_anomaly"]:
            false_alarms += sum(1 for r in event_results if r.is_anomaly)

    anomalies = [r for r in all_results if r.is_anomaly]
    severity_counts = Counter(r.severity for r in anomalies)
    sensor_type_counts = Counter(r.sensor_type for r in anomalies)

    print("=" * 88)
    print("CityMind ML — Akış Anomali Tespiti Özeti (Hibrit Kayan Z-Score + MAD)")
    print("=" * 88)
    print(
        f"Yapılandırma       : window_size={config.window_size}, min_samples={config.min_samples}, "
        f"z_threshold={config.z_threshold}, mad_threshold={config.mad_threshold}"
    )
    print(
        f"İşlenen Olaylar    : Toplam={len(events)} "
        f"(Normal/Bozuk={len(normal_events)}, Enjekte Sıçrama={len(spike_events)})"
    )
    print(f"Metrik Analizi     : {len(all_results)} değerlendirme | Yanlış Alarm={false_alarms}")
    print(f"Tespit Edilen      : {len(anomalies)} anomali")
    print(
        "Önem Dağılımı      : "
        + ", ".join(
            f"{lvl}={severity_counts.get(lvl, 0)}" for lvl in ("low", "medium", "high", "critical")
        )
    )
    print(
        "Alan Dağılımı      : "
        + ", ".join(
            f"{stype}={sensor_type_counts.get(stype, 0)}"
            for stype in ("traffic", "air_quality", "energy")
        )
    )
    print("-" * 88)
    print("Tespit Edilen Anomaliler:")
    for idx, item in enumerate(anomalies, start=1):
        base_txt = f"{item.baseline_mean:.2f}" if item.baseline_mean is not None else "null"
        print(
            f"  [{idx:02d}] [{item.severity.upper():8s}] {item.sensor_id} | {item.metric_name:16s} | "
            f"değer={item.value:8.2f} | taban={base_txt:7s} | skor={item.score:6.2f}"
        )
        print(f"       Açıklama: {item.reason}")
    print("=" * 88)

    return all_results


if __name__ == "__main__":
    run_demo()
