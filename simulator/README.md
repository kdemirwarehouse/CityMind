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

---

## 4. Fırat Üniversitesi pilotu için SUMO yol ağı

Elazığ'daki kampüs ve çevresinin OpenStreetMap (OSM) verisini indirip otomobil
ağını oluşturabilirsiniz. Bu aşamada araç talebi, rota üretimi ve canlı telemetri
bağlantısı yoktur. Mevcut sensör simülatörü SUMO kurulmadan çalışır.

### Kurulum

Depo kökünde Python 3.12 ile sanal ortam oluşturun. PowerShell'de `python`
komutunun 3.12 sürümünü gösterdiğini kontrol edin.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Linux ve macOS kabuklarında aşağıdaki komutları kullanın.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
```

Etkin ortamda proje bağımlılıklarını ve pilot için kullanılan SUMO sürümünü
kurun. İki araç da 1.29.0 göstermelidir.

```sh
python -m pip install -r requirements.txt
python -m pip install eclipse-sumo==1.29.0 sumo-data==1.29.0
netconvert --version
sumo --version
```

### İlk indirme, dönüşüm ve kontrol

```sh
python -m simulator.sumo.prepare --download --output build/firat
python -m simulator.sumo.analysis --osm build/firat/map.osm --net build/firat/map.net.xml
sumo -c build/firat/run.sumocfg --no-step-log --duration-log.statistics
```

İlk komut `map.osm` girdisini, `map.net.xml` ağını, `run.sumocfg` koşu
ayarlarını ve `manifest.json` kaydını oluşturur. İkinci komut yol türlerini,
bağlı bileşenleri, kavşak adaylarını ve sinyalleri JSON olarak terminale yazar.
Sinyalli geçitler de SUMO'da sinyalli düğüm olabilir. Sayımları
[ADR-0002](../contracts/adr/0002-geospatial-foundation.md) ölçütleri ve
[pilot bulgularıyla](../docs/firat-pilot.md) karşılaştırın. Son komut ağı
yükler. Varsayılan koşunun 3.600 simülasyon saniyesinde sıfır araçla bitmesi beklenir.

### Aynı girdiyi çevrimdışı kullanma

OSM yanıtı zamanla değişebilir. İlk koşunun `build/firat` dizinini Git dışında
saklayın. Tekrarda ilk manifestteki `osm_sha256` değerini kullanarak arşivlenen
XML'i doğrulayın. PowerShell'de özeti şöyle okuyun.

```powershell
$digest = (Get-Content -Raw -Encoding UTF8 build/firat/manifest.json | ConvertFrom-Json).osm_sha256
```

Linux ve macOS için eşdeğer komut aşağıdadır.

```sh
digest=$(python -c "import json; print(json.load(open('build/firat/manifest.json', encoding='utf-8'))['osm_sha256'])")
```

Her iki kabukta da aynı dosyadan yeni bir dizine dönüşüm yapın.

```sh
python -m simulator.sumo.prepare --osm build/firat/map.osm --sha256 "$digest" --config simulator/sumo/pilot.json --output build/firat-tekrar
```

İki manifestteki `net_sha256` değerlerini karşılaştırın. Tekrar için aynı
araç sürümünü, dönüşüm seçeneklerini ve [pilot ayarlarını](sumo/pilot.json)
koruyun. Farklı bir senaryo için dosyanın kopyasını `--config` ile verin.
`bbox` sırası WGS84 dereceleriyle batı, güney, doğu, kuzeydir. Varsayılan
`run.seed` değeri 42, `step_seconds` değeri 1, `duration_seconds` değeri
3600'dür. Süre adımın tam katı olmalıdır. SUMO sıfırdan başlar. Manifestteki
`start_utc` değeri bu anı gelecekteki [adaptör](../contracts/sumo-adapter-v1.md)
için UTC'ye eşler.

Her çalıştırmada yeni veya boş bir `--output` dizini seçin. İndirme
başarısız olursa sakladığınız XML'i `--osm` ile kullanın. Özet uyuşmazsa
ilk manifestle doğru XML'i eşleştirin. `netconvert` bulunamazsa sanal
ortamın etkin olduğunu ve sürüm komutunun çalıştığını kontrol edin.

Veri kaynağı [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright).
Türetilen veri tabanını paylaşırken atfı ve aynı lisans koşullarını koruyun.
