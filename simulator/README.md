# CityMind Sanal Şehir Sensör Simülatörü (`simulator/`)

`simulator/`, **CityMind** akıllı şehir platformu için `contracts/telemetry_schema.json` (`v1.0.0`) kontratına %100 uyumlu, günlük döngüsel (diurnal) örüntülere sahip, seed tabanlı deterministik ve kontrollü anomali enjeksiyonu destekleyen sentetik telemetri üretecidir.

---

## 1. Özellikler

- **Tam Kontrat Uyumu (`1.0.0`):** Her olay `schema_version`, `event_id` (UUID v4), `sensor_id`, `zone_id`, `sensor_type`, `timestamp` (ISO-8601 UTC `Z`), `location` (`lat`, `lon`), `metrics` ve `is_injected_anomaly` alanlarını eksiksiz üretir.
- **Üç Sensör Alanı ve Şehir Topolojisi:**
  - `traffic`: `congestion_index` (`0..100`), `avg_speed_kmh` (`>= 0`), `vehicle_count` (`int >= 0`)
  - `air_quality`: `pm25_ug_m3` (`>= 0`), `co2_ppm` (`>= 0`), `aqi` (`int 0..500`)
  - `energy`: `load_kw` (`>= 0`), `voltage_v` (`> 0`), `renewable_ratio` (`0.0..1.0`)
  - Varsayılan bölgeler: `zone-rektorluk`, `zone-muhendislik`, `zone-hastane`, `zone-teknoloji` (her adımda 4 bölge × 3 sensör = 12 olay).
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
ağını oluşturabilirsiniz. Aşağıdaki ağ kontrolü araçsız çalışır. Sentetik
araç talebi, rota üretimi ve HTTP telemetrisi için [trafik koşusu
rehberini](../README.md) izleyin. Sensör simülatörü SUMO kurulmadan çalışır.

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

Pip paketindeki komutlar, `SUMO_HOME` tanımlı değilse kendi kurulum dizinini
kullanır. Elle kurduysanız `SUMO_HOME` değişkenini
`data/typemap/osmNetconvert.typ.xml` dosyasını içeren SUMO kök dizinine
ayarlayın ve bu dizinin `bin` alt dizinini `PATH` değişkenine ekleyin.
Araçlar tip dosyasını bulamıyorsa eski bir `SUMO_HOME` tanımını kontrol edin.

### Ağı açma ve çalıştırma

`build/firat-v2/` Git dışında tutulur. Bu dizinde `map.osm`, `map.net.xml`
ve `run.sumocfg` hazırsa doğrudan aşağıdaki komutları çalıştırın. Dosyalar
yoksa önce bir sonraki bölümdeki iki hazırlama yönteminden birini seçin.

```sh
python -m simulator.sumo.analysis --osm build/firat-v2/map.osm --net build/firat-v2/map.net.xml
sumo -c build/firat-v2/run.sumocfg --no-step-log --duration-log.statistics
```

İlk komut analizi JSON olarak terminale yazar. İkinci komut ağı yükler.
Varsayılan koşu 3.600 simülasyon saniyesinde sıfır araçla biter.
Masaüstünde aynı ağı ve sinyalleri SUMO arayüzünde incelemek için
depo kökünden şu komutu çalıştırın.

```sh
sumo-gui -c build/firat-v2/run.sumocfg
```

Analiz, otomobillere açık yollarda en az üç farklı komşusu olan düğümü
kavşak adayı sayar. Sinyal kontrollü kavşakta ayrıca en az bir otomobil
hareketinin geçerli bir sinyal planıyla eşleşmesi gerekir. Tek yönlü
yaklaşım sinyalleri, aynı OSM yolunda 35 metre içindeki kavşakla birleştirilir.
Yaya geçidi sinyalleri ayrı kalır. Hazır pilot ağı on sinyal kontrollü
kavşak içerir. Araç talebi eklemeden, bu kavşakların her birinden bir test
aracı geçirerek sinyal hareketlerini kontrol edin.

```sh
python -m pytest -q tests/verify_sumo_pilot.py
```

Ayrıntılar için
[ADR-0002](../contracts/adr/0002-geospatial-foundation.md),
[ADR-0003](../contracts/adr/0003-signal-topology.md) ve
[pilot bulgularına](../docs/firat-pilot.md) bakın.

### Ağı hazırlama

Her dönüşüm için yeni veya boş bir `--output` dizini seçin. Aşağıdaki
komutlar eski `build/firat/` arşivini korur.

**Arşiv varsa** ilk pilotun ham XML dosyasını aşağıdaki SHA-256 özetiyle
doğrulayarak çevrimdışı dönüştürün. Başka bir kesit kullanıyorsanız o
kesitin ilk `manifest.json` dosyasındaki `osm_sha256` değerini girin.

```sh
python -m simulator.sumo.prepare --osm build/firat/map.osm --sha256 9e25ce32c89ec68105fe31d7b8c25a7c89c332d95db5a94e71e6f8326c4ffa6e --config simulator/sumo/pilot.json --output build/firat-v2
```

**Arşiv yoksa** güncel kesiti OSM üzerinden alın. Yanıt zamanla değişebilir.

```sh
python -m simulator.sumo.prepare --download --output build/firat-v2
```

Hazırlama aracı ham `map.osm` dosyasını aynen saklar. `roads.osm` ara
dosyasından erişimi kısıtlı yolları ve `service=*` alt türü belirtilen
servis yollarını çıkarır. Kalan `highway=service` yolları için
`service.typ.xml` otomobil erişimini tanımlar. Tek yönlü yaklaşım sinyali
ile kavşak arasında uygun eşleşme varsa araç bunu `signals.nod.xml`
dosyasına yazar. `netconvert` yalnızca `passenger` sınıfına açık yol
parçalarını tutar. Genel sinyal tahmini kapalıdır.

Tekrar için çıktı dizinini Git dışında saklayın. Aynı ham XML, kod, araç
sürümü, dönüşüm seçenekleri ve [pilot ayarlarıyla](sumo/pilot.json)
üretilen ağların `manifest.json` kayıtlarındaki `net_sha256` değerlerini
karşılaştırın. Farklı bir senaryo için ayarların kopyasını `--config` ile verin.
`bbox` sırası WGS84 dereceleriyle batı, güney, doğu, kuzeydir. Varsayılan
`run.seed` değeri 42, `step_seconds` değeri 1, `duration_seconds` değeri
3600'dür. Süre adımın tam katı olmalıdır. SUMO sıfırdan başlar. Manifestteki
`start_utc` değeri bu anı UTC'ye eşler. Trafik koşusunda
[adaptör](../contracts/sumo-adapter-v1.md) senaryonun kendi zaman ayarlarını kullanır.

Veri kaynağı [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright).
Türetilen veri tabanını paylaşırken atfı ve aynı lisans koşullarını koruyun.

## Işık kontrolü karşılaştırması

Yöntemler [ADR-0008](../contracts/adr/0008-signal-control-comparison.md) ve
[ADR-0009](../contracts/adr/0009-rl-signal-control.md) içindedir. Komutlar depo
kökünden çalıştırılır ve `build/firat-v2/map.net.xml` gerektirir.

```sh
python -m simulator.sumo.train      # RL tablosunu yeniden eğitir
python -m simulator.sumo.compare    # build/signal-compare/results.json
python -m scripts.signal_report     # grafik, özet ve README tablosu
```

`rl-policy.json` varsa karşılaştırmaya RL yöntemi de katılır. Talep
sentetiktir ve ışık süreleri gerçek faz süreleri değildir.


## Kampüs ring hattı

Yöntem [ADR-0010](../contracts/adr/0010-campus-ring-line.md) içindedir.

```sh
python -m simulator.sumo.ring               # build/ring/results.json
python -m simulator.sumo.ring --seeds 1 2   # parça parça; biten tohum atlanır
python -m scripts.ring_report               # harita, grafik ve README tablosu
```

Kod veya ayar değiştiyse önce `build/ring` dizinini silin. Bellek azsa
`--workers 2` kullanın.
