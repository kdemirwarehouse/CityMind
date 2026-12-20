"""CityMind çapraz modül (`contracts`, `simulator`, `backend`, `ml`) entegrasyon test paketi.

Bu test paketi; sentetik telemetri üretimi, JSON Schema kontrat uyumu, FastAPI
veri alım / sorgulama / özet uç noktaları, negatif şema doğrulamaları, akış
anomali tespiti ve bellek içi depo izolasyonunu uçtan uca deterministik olarak doğrular.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any, Iterator

from fastapi.testclient import TestClient
import jsonschema
import pytest

from backend.main import create_app, store as global_backend_store
from backend.store import TelemetryStore
from ml import AnomalyResult, DetectorConfig, StreamingAnomalyDetector
from simulator import SENSOR_TYPES, SimulationConfig, TelemetrySimulator

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_SCHEMA_PATH = WORKSPACE_ROOT / "contracts" / "telemetry_schema.json"
FIXED_START_TIMESTAMP = "2026-12-20T09:00:00Z"


@pytest.fixture(scope="session")
def telemetry_contract_schema() -> dict[str, Any]:
    """`contracts/telemetry_schema.json` kontrat şemasını diskten yükler."""
    with CONTRACT_SCHEMA_PATH.open("r", encoding="utf-8") as fp:
        return json.load(fp)


@pytest.fixture(scope="session")
def event_schema_validator(
    telemetry_contract_schema: dict[str, Any],
) -> jsonschema.Draft202012Validator:
    """Telemetri olay zarfı için JSON Schema Draft 2020-12 doğrulayıcısı döndürür."""
    jsonschema.Draft202012Validator.check_schema(telemetry_contract_schema)
    return jsonschema.Draft202012Validator(
        telemetry_contract_schema,
        format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER,
    )


@pytest.fixture(scope="session")
def anomaly_schema_validator(
    telemetry_contract_schema: dict[str, Any],
) -> jsonschema.Draft202012Validator:
    """`$defs.AnomalyResult` alt şeması için JSON Schema Draft 2020-12 doğrulayıcısı döndürür."""
    anomaly_subschema = {
        "$schema": telemetry_contract_schema["$schema"],
        "$defs": telemetry_contract_schema["$defs"],
        "$ref": "#/$defs/AnomalyResult",
    }
    return jsonschema.Draft202012Validator(
        anomaly_subschema,
        format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER,
    )


@pytest.fixture(autouse=True)
def reset_global_backend_store() -> Iterator[None]:
    """Varsayılan `backend.main.store` durumunu her testten önce ve sonra sıfırlar."""
    global_backend_store.clear()
    yield
    global_backend_store.clear()


@pytest.fixture()
def isolated_store() -> Iterator[TelemetryStore]:
    """Her test için bağımsız ve test sonunda temizlenen bellek içi depo sağlar."""
    test_store = TelemetryStore(max_telemetry=1_000, max_anomalies=500)
    test_store.clear()
    yield test_store
    test_store.clear()


@pytest.fixture()
def api_client(isolated_store: TelemetryStore) -> Iterator[TestClient]:
    """İzole `TelemetryStore` bağlı FastAPI `TestClient` örneği oluşturur."""
    test_app = create_app(custom_store=isolated_store)
    with TestClient(test_app) as client:
        yield client


# ---------------------------------------------------------------------------
# 1. Senaryo: Simulator kontrat uyumu ve seed determinizmi
# ---------------------------------------------------------------------------


def test_simulator_generates_contract_compliant_and_deterministic_events(
    event_schema_validator: jsonschema.Draft202012Validator,
) -> None:
    """`simulator` tüm sensör tipleri için şemaya tam uyumlu ve aynı `seed` ile özdeş olaylar üretmelidir."""
    cfg_a = SimulationConfig(
        seed=42,
        interval=5.0,
        anomaly_rate=0.25,
        anomaly_multiplier=2.5,
        enable_anomalies=True,
        start_timestamp=FIXED_START_TIMESTAMP,
    )
    cfg_b = SimulationConfig(
        seed=42,
        interval=5.0,
        anomaly_rate=0.25,
        anomaly_multiplier=2.5,
        enable_anomalies=True,
        start_timestamp=FIXED_START_TIMESTAMP,
    )
    cfg_different = SimulationConfig(
        seed=99,
        interval=5.0,
        anomaly_rate=0.25,
        anomaly_multiplier=2.5,
        enable_anomalies=True,
        start_timestamp=FIXED_START_TIMESTAMP,
    )

    events_a = list(TelemetrySimulator(cfg_a).iter_events(ticks=4))
    events_b = list(TelemetrySimulator(cfg_b).iter_events(ticks=4))
    events_diff = list(TelemetrySimulator(cfg_different).iter_events(ticks=4))

    # Aynı seed + start_timestamp ile JSON serileştirmesi dahil birebir aynı çıktı
    assert events_a == events_b
    assert json.dumps(events_a, sort_keys=True) == json.dumps(events_b, sort_keys=True)
    # Farklı seed farklı olay kimlikleri ve metrik değerleri üretmeli
    assert events_a != events_diff

    observed_types = {ev["sensor_type"] for ev in events_a}
    assert observed_types == set(SENSOR_TYPES) == {"traffic", "air_quality", "energy"}

    # Üretilen her olay JSON serileştirilebilir ve contracts/telemetry_schema.json ile uyumlu olmalı
    for event in events_a:
        roundtrip_event = json.loads(json.dumps(event))
        event_schema_validator.validate(roundtrip_event)


# ---------------------------------------------------------------------------
# 2. Senaryo: Simulator -> Backend tekil/toplu ingest ve latest/summary sorguları
# ---------------------------------------------------------------------------


def test_simulator_to_backend_single_and_batch_ingest_and_visibility(
    api_client: TestClient,
) -> None:
    """`simulator` olayları tekil ve batch uçlarından 201 ile alınmalı; latest ve summary uçlarında görünmelidir."""
    sim = TelemetrySimulator(
        SimulationConfig(
            seed=101,
            interval=10.0,
            enable_anomalies=False,
            start_timestamp=FIXED_START_TIMESTAMP,
        )
    )
    tick_0 = sim.generate_tick(tick_index=0)  # 4 bölge x 3 sensör = 12 olay
    tick_1 = sim.generate_tick(tick_index=1)  # 12 olay

    # Tekil gönderim: her üç sensör tipinden ilk bölge olaylarını gönder (3 olay)
    single_events = tick_0[:3]
    assert {e["sensor_type"] for e in single_events} == {"traffic", "air_quality", "energy"}

    for ev in single_events:
        resp = api_client.post("/api/v1/telemetry", json=ev)
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["accepted"] == 1
        assert body["event_ids"] == [ev["event_id"]]

    # Kalan tick_0 olayları + tüm tick_1 olaylarını batch olarak gönder (9 + 12 = 21 olay)
    batch_events = tick_0[3:] + tick_1
    batch_resp = api_client.post("/api/v1/telemetry/batch", json={"events": batch_events})
    assert batch_resp.status_code == 201, batch_resp.text
    batch_body = batch_resp.json()
    assert batch_body["accepted"] == len(batch_events)
    assert batch_body["total_stored"] == len(tick_0) + len(tick_1)

    # İdempotency kontrolü: aynı olayı tekrar göndermek toplam sayıyı artırmamalı
    dup_resp = api_client.post("/api/v1/telemetry", json=single_events[0])
    assert dup_resp.status_code == 201
    assert dup_resp.json()["accepted"] == 0
    assert dup_resp.json()["total_stored"] == 24

    # GET /api/v1/telemetry/latest doğrulaması (tümü ve filtreli)
    latest_resp = api_client.get("/api/v1/telemetry/latest", params={"limit": 50})
    assert latest_resp.status_code == 200
    latest_body = latest_resp.json()
    assert latest_body["count"] == 24
    returned_ids = {item["event_id"] for item in latest_body["items"]}
    expected_ids = {ev["event_id"] for ev in (tick_0 + tick_1)}
    assert returned_ids == expected_ids

    filtered_resp = api_client.get(
        "/api/v1/telemetry/latest",
        params={"zone_id": "zone-kadikoy", "sensor_type": "traffic"},
    )
    assert filtered_resp.status_code == 200
    filtered_body = filtered_resp.json()
    assert filtered_body["count"] == 2
    assert all(
        item["zone_id"] == "zone-kadikoy" and item["sensor_type"] == "traffic"
        for item in filtered_body["items"]
    )

    # GET /api/v1/dashboard/summary doğrulaması
    summary_resp = api_client.get("/api/v1/dashboard/summary")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_events"] == 24
    assert summary["active_sensors"] == 12
    assert summary["total_anomalies"] == 0
    assert summary["sensor_type_stats"]["traffic"]["event_count"] == 8
    assert summary["sensor_type_stats"]["air_quality"]["event_count"] == 8
    assert summary["sensor_type_stats"]["energy"]["event_count"] == 8
    assert summary["sensor_type_stats"]["traffic"]["avg_congestion_index"] is not None
    assert summary["sensor_type_stats"]["air_quality"]["avg_pm25_ug_m3"] is not None
    assert summary["sensor_type_stats"]["energy"]["avg_load_kw"] is not None
    assert {z["zone_id"] for z in summary["zones"]} == {
        "zone-kadikoy",
        "zone-besiktas",
        "zone-sisli",
        "zone-uskudar",
    }


# ---------------------------------------------------------------------------
# 3. Senaryo: Geçersiz veri yüklerinin 422 ile reddedilmesi
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mutation_name", "mutator"),
    [
        (
            "missing_required_sensor_id",
            lambda ev: ev.pop("sensor_id"),
        ),
        (
            "missing_required_metrics",
            lambda ev: ev.pop("metrics"),
        ),
        (
            "out_of_range_traffic_congestion_gt_100",
            lambda ev: ev["metrics"].update({"congestion_index": 125.0}),
        ),
        (
            "out_of_range_location_lat_gt_90",
            lambda ev: ev["location"].update({"lat": 95.5}),
        ),
        (
            "out_of_range_energy_zero_voltage",
            lambda ev: (
                ev.update({"sensor_type": "energy"}),
                ev.update(
                    {
                        "metrics": {
                            "load_kw": 500.0,
                            "voltage_v": 0.0,  # exclusiveMinimum: 0.0 ihlali
                            "renewable_ratio": 0.25,
                        }
                    }
                ),
            ),
        ),
        (
            "mismatched_sensor_type_and_metrics",
            lambda ev: (
                ev.update({"sensor_type": "traffic"}),
                ev.update(
                    {
                        "metrics": {
                            "pm25_ug_m3": 18.5,
                            "co2_ppm": 415.0,
                            "aqi": 55,
                        }
                    }
                ),
            ),
        ),
    ],
)
def test_backend_rejects_invalid_telemetry_payloads_with_422(
    api_client: TestClient,
    mutation_name: str,
    mutator: Any,
) -> None:
    """Eksik zorunlu alan, sınır dışı metrik ve uyumsuz `sensor_type`/`metrics` yükleri 422 ile reddedilmelidir."""
    base_event = TelemetrySimulator(
        SimulationConfig(seed=42, enable_anomalies=False, start_timestamp=FIXED_START_TIMESTAMP)
    ).generate_tick(0)[0]
    assert base_event["sensor_type"] == "traffic"

    invalid_payload = copy.deepcopy(base_event)
    mutator(invalid_payload)

    single_resp = api_client.post("/api/v1/telemetry", json=invalid_payload)
    assert single_resp.status_code == 422, f"{mutation_name} tekil uçta 422 döndürmedi: {single_resp.text}"
    err_body = single_resp.json()
    assert err_body["error"]["code"] == "VALIDATION_ERROR"

    batch_resp = api_client.post("/api/v1/telemetry/batch", json={"events": [invalid_payload]})
    assert batch_resp.status_code == 422, f"{mutation_name} batch uçta 422 döndürmedi: {batch_resp.text}"

    # Geçersiz isteklerin ardından depoya hiçbir kayıt sızmamış olmalı
    summary = api_client.get("/api/v1/dashboard/summary").json()
    assert summary["total_events"] == 0


# ---------------------------------------------------------------------------
# 4. Senaryo: ML StreamingAnomalyDetector -> Backend /api/v1/anomalies akışı
# ---------------------------------------------------------------------------


def test_ml_detector_warmup_normal_spike_nan_inf_and_backend_anomaly_ingest(
    api_client: TestClient,
    anomaly_schema_validator: jsonschema.Draft202012Validator,
) -> None:
    """ML dedektörü soğuk başlangıç/normal akışta yanlış alarm üretmemeli, sıçramayı yakalamalı,
    `NaN`/`Inf` değerlerinde çökmemeli ve sonuçları `POST /api/v1/anomalies` tarafından kabul edilmelidir.
    """
    detector_cfg = DetectorConfig(
        window_size=30,
        min_samples=10,
        z_threshold=3.0,
        mad_threshold=3.5,
    )
    detector = StreamingAnomalyDetector(config=detector_cfg)

    # Normal simulator akışı (15 tick: ilk 10 tick soğuk başlangıç, sonraki 5 tick normal pencere)
    normal_sim = TelemetrySimulator(
        SimulationConfig(
            seed=21,
            interval=1.0,
            enable_anomalies=False,
            start_timestamp=FIXED_START_TIMESTAMP,
        )
    )

    warmup_results: list[AnomalyResult] = []
    post_warmup_normal_results: list[AnomalyResult] = []

    for tick_idx, tick_events in enumerate(normal_sim.iter_ticks(ticks=15)):
        tick_results = detector.evaluate_batch(tick_events)
        if tick_idx < detector_cfg.min_samples:
            warmup_results.extend(tick_results)
        else:
            post_warmup_normal_results.extend(tick_results)

    # Soğuk başlangıçta tüm sonuçlar baseline_mean=None, is_anomaly=False, severity='none' olmalı
    assert len(warmup_results) == 10 * 12 * 3
    assert all(not r.is_anomaly and r.severity == "none" and r.baseline_mean is None for r in warmup_results)

    # Normal akışta taban çizgisi hesaplanmalı ve yanlış alarm (false positive) olmamalı
    assert len(post_warmup_normal_results) == 5 * 12 * 3
    assert all(r.baseline_mean is not None for r in post_warmup_normal_results)
    assert sum(1 for r in post_warmup_normal_results if r.is_anomaly) == 0

    # NaN ve Inf içeren bozuk olaylar çökmeden güvenli şekilde işlenmeli ve pencereyi bozmamalı
    corrupted_event = copy.deepcopy(normal_sim.generate_tick(tick_index=15)[0])
    target_sensor_id = corrupted_event["sensor_id"]
    window_before = detector.get_window_values(target_sensor_id, "congestion_index")
    corrupted_event["metrics"] = {
        "congestion_index": float("nan"),
        "avg_speed_kmh": float("inf"),
        "vehicle_count": float("-inf"),
    }
    corrupted_results = detector.evaluate_event(corrupted_event)
    assert len(corrupted_results) == 3
    assert all(
        not r.is_anomaly
        and r.severity == "none"
        and math.isfinite(r.value)
        and math.isfinite(r.score)
        for r in corrupted_results
    )
    assert detector.get_window_values(target_sensor_id, "congestion_index") == window_before

    # Ani sıçrama (spike) enjeksiyonu: simulator üzerinden yüksek çarpanlı anomali üret
    spike_sim = TelemetrySimulator(
        SimulationConfig(
            seed=21,
            interval=1.0,
            enable_anomalies=True,
            anomaly_rate=1.0,
            anomaly_multiplier=3.0,
            start_timestamp=FIXED_START_TIMESTAMP,
        )
    )
    spike_tick_events = spike_sim.generate_tick(tick_index=16)
    spike_results = detector.evaluate_batch(spike_tick_events)
    detected_anomalies = [r for r in spike_results if r.is_anomaly]

    assert len(detected_anomalies) > 0
    # Her üç sensör tipinde de en az bir anomali yakalanmış olmalı
    assert {r.sensor_type for r in detected_anomalies} == {"traffic", "air_quality", "energy"}
    assert all(r.severity in {"low", "medium", "high", "critical"} for r in detected_anomalies)

    # Üretilen AnomalyResult kayıtlarını (anomali + NaN güvenlik sonucu dahil) kontrata ve backend'e doğrula
    records_to_ingest = detected_anomalies[:6] + corrupted_results[:1]
    for record in records_to_ingest:
        payload = record.model_dump()
        anomaly_schema_validator.validate(payload)
        resp = api_client.post("/api/v1/anomalies", json=payload)
        assert resp.status_code == 201, resp.text
        stored = resp.json()
        assert stored["event_id"] == record.event_id
        assert stored["metric_name"] == record.metric_name
        assert stored["is_anomaly"] == record.is_anomaly

    # Backend GET /api/v1/anomalies ve GET /api/v1/dashboard/summary üzerinden doğrula
    list_resp = api_client.get("/api/v1/anomalies")
    assert list_resp.status_code == 200
    assert list_resp.json()["count"] == len(records_to_ingest)

    summary_resp = api_client.get("/api/v1/dashboard/summary")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_anomalies"] == 6
    assert len(summary["recent_anomalies"]) == 6


# ---------------------------------------------------------------------------
# 5. Senaryo: Testler arası Backend bellek deposu izolasyonu
# ---------------------------------------------------------------------------


def test_store_isolation_step_1_populate_state(
    api_client: TestClient,
    isolated_store: TelemetryStore,
) -> None:
    """İzolasyon testi 1. adım: depoya telemetri ve anomali verisi yazar."""
    assert isolated_store.get_counts() == (0, 0)

    event = TelemetrySimulator(
        SimulationConfig(seed=7, enable_anomalies=False, start_timestamp=FIXED_START_TIMESTAMP)
    ).generate_tick(0)[0]
    resp = api_client.post("/api/v1/telemetry", json=event)
    assert resp.status_code == 201
    assert isolated_store.get_counts() == (1, 0)


def test_store_isolation_step_2_verify_clean_state(
    api_client: TestClient,
    isolated_store: TelemetryStore,
) -> None:
    """İzolasyon testi 2. adım: önceki testten hiçbir telemetri veya anomali kaydı kalmadığını doğrular."""
    assert isolated_store.get_counts() == (0, 0)

    health = api_client.get("/health").json()
    assert health["telemetry_count"] == 0
    assert health["anomaly_count"] == 0

    latest = api_client.get("/api/v1/telemetry/latest").json()
    assert latest["count"] == 0
    assert latest["items"] == []
