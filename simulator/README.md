# CityMind Sanal Şehir Sensör Simülatörü (`simulator/`)

`simulator/`, **CityMind** akıllı şehir platformu için `contracts/telemetry_schema.json` (`v1.0.0`) kontratına %100 uyumlu, günlük döngüsel (diurnal) örüntülere sahip, seed tabanlı deterministik ve kontrollü anomali enjeksiyonu destekleyen sentetik telemetri üretecidir.

---

## 1. Özellikler

- **Tam Kontrat Uyumu (`1.0.0`):** Her olay `schema_version`, `event_id` (UUID v4), `sensor_id`, `zone_id`, `sensor_type`, `timestamp` (ISO-8601 UTC `Z`), `location` (`lat`, `lon`), `metrics` ve `is_injected_anomaly` alanlarını eksiksiz üretir.
- **Üç Sensör Alanı ve Şehir Topolojisi:**
  - `traffic`: `congestion_index` (`0..100`), `avg_speed_kmh` (`>= 0`), `vehicle_count` (`int >= 0`)
  - `air_quality`: `pm25_ug_m3` (`>= 0`), `co2_ppm` (`>= 0`), `aqi` (`int 0..500`)
  - `energy`: `load_kw` (`>= 0`), `voltage_v` (`> 0`), `renewable_ratio` (`0.0..1.0`)
  - Varsayılan bölgeler: `zone-kadikoy`, `zone-besiktas`, `zone-sisli`, `zone-uskudar` (her adımda 4 bölge × 3 sensör = 12 olay).
- **Deterministik PRNG (`seed`):** Aynı `--seed` değeriyle çalıştırıldığında süreçler arası (`PYTHONHASHSEED`'den bağımsız) birebir aynı `event_id`, `metrics` ve `is_injected_anomaly` dizisini üretir.
- **Kontrollü Anomali Enjeksiyonu:** Ani sıçrama (`spike`) ve ani düşüş (`drop`) anomalilerini `--anomaly-rate` ve `--anomaly-multiplier` ile enjekte eder veya `--no-anomalies` / `--anomaly-rate 0` ile tamamen kapatır.
- **HTTP Alım ve Geri Basınç Desteği:** `--endpoint` verildiğinde `httpx` ile hem tekil (`/api/v1/telemetry`) hem de yığın (`/api/v1/telemetry/batch`, maksimum 500 olay) uçlarına üstel geri çekilme (exponential backoff + `Retry-After`) desteğiyle gönderim yapar.

---

## 2. CLI Kullanımı

### Yalnızca JSONL Çıktısı (Stdout)

```powershell
python -m simulator.main --ticks 3 --interval 0 --seed 42
```

### Anomali Oranı ve Sabit Başlangıç Zaman Damgası ile Çalıştırma

```powershell
python -m simulator.main --ticks 5 --interval 0 --seed 42 --anomaly-rate 0.15 --start-timestamp 2026-12-20T09:00:00Z
```

### Anomalileri Tamamen Kapatarak Çalıştırma

```powershell
python -m simulator.main --ticks 3 --interval 0 --seed 42 --no-anomalies
```

### Backend Tekil veya Batch Ucuna Canlı Gönderim (`httpx`)

```powershell
# Tekil olay alım ucu (POST /api/v1/telemetry)
python -m simulator.main --ticks 10 --interval 1.0 --seed 42 --anomaly-rate 0.10 --endpoint http://localhost:8000/api/v1/telemetry

# Toplu (batch) olay alım ucu (POST /api/v1/telemetry/batch)
python -m simulator.main --ticks 20 --interval 0.5 --seed 42 --endpoint http://localhost:8000/api/v1/telemetry/batch
```

> Not: `--ticks 0` verildiğinde simülatör `Ctrl+C` (`SIGINT` / `SIGTERM`) sinyali alana kadar kesintisiz akış üretir ve düzgün şekilde (graceful shutdown) kapanır.

---

## 3. Python API Kullanımı (QA ve Modül Entegrasyonu)

```python
from simulator import SimulationConfig, TelemetrySimulator, generate_tick, iter_ticks

# Tek bir simülasyon adımı (12 sensör olayı)
events_t0 = generate_tick(0, timestamp="2026-12-20T08:30:00Z", seed=42, anomaly_rate=0.2)

# Birden fazla adım üzerinde yineleme
for tick_events in iter_ticks(ticks=3, seed=42, anomaly_rate=0.1):
    assert len(tick_events) == 12

# Özel yapılandırma ile sınıf tabanlı kullanım
cfg = SimulationConfig(seed=99, interval=0.0, anomaly_rate=0.0, enable_anomalies=False)
sim = TelemetrySimulator(cfg)
clean_events = sim.generate_tick(0)
assert all(not ev["is_injected_anomaly"] for ev in clean_events)
```
