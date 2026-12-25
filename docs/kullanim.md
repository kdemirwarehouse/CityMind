# Mimari ve kullanım

[← README](../README.md)

## Mimari

Çizgiler çalışan bağlantıları gösterir.

```mermaid
flowchart LR
    OSM["OpenStreetMap kesiti"] --> PREP["Ağ hazırlama<br/>(netconvert)"]
    PREP --> NET["SUMO ağı"]
    DEMAND["Sentetik talep<br/>senaryosu"] --> RUN["SUMO + TraCI<br/>koşu yöneticisi"]
    NET --> RUN
    RUN --> FILES["kpi.jsonl<br/>telemetry.jsonl"]
    FILES --> IMG["README görselleri"]
    RUN -- "HTTP (isteğe bağlı)" --> API["FastAPI backend<br/>(bellek içi depo)"]
    SIM["Bağımsız sensör<br/>simülatörü"] -- "HTTP (isteğe bağlı)" --> API
    API --> REST["REST API"]

    API -- "yeni olay" --> ML["ML anomali tespiti"]
    ML -- "anomaliler" --> API
    NET --> ROADS["Yol dosyası<br/>(GeoJSON)"]
    ROADS --> API
    REST --> DASH["Harita ekranı<br/>(Leaflet)"]
    SIGNAL["Işık kontrolü<br/>(kuyruk kuralı veya RL)"] -- "TraCI" --> RUN
```

## Sistem nasıl çalışıyor?

1. `netconvert`, [OSM yol ağını](../contracts/adr/0002-geospatial-foundation.md)
   ve [sinyal eşlemelerini](../contracts/adr/0003-signal-topology.md) SUMO ağına dönüştürür.
2. Senaryo binek araçlarının kalkışlarını ve rotalarını belirler.
   [TraCI adaptörü](../contracts/sumo-adapter-v1.md) SUMO’yu adım adım çalıştırır.
   [Koşu yöneticisi](../simulator/sumo/run.py) yerel göstergeleri (KPI) ve
   sensör olaylarını ayrı dosyalara yazar.
3. İsteğe bağlı [FastAPI backend](../backend/README.md), [telemetri v1](../contracts/telemetry_schema.json)
   olaylarını doğrular, sınırlı bellekte tutar ve REST API üzerinden sunar.
   Her yeni olay [ML modülünden](../ml/README.md) geçer. Son gözlemlerin eğiliminden
   belirgin sapan değerler `GET /api/v1/anomalies` ucunda görünür
   ([ADR-0005](../contracts/adr/0005-inline-anomaly-detection.md)).

   Sentetik veride ölçülen yakalama ve yanlış alarm sayıları
   [ML belgesindedir](../ml/README.md); gerçek sensör başarımını göstermez.

[Bağımsız sensör simülatörü](../simulator/README.md) trafik, hava kalitesi ve
enerji olayları üretir. Bu prototipi SUMO olmadan kullanmak için sanal
ortamda yalnızca `python -m pip install -r requirements.txt` çalıştırıp
`python -m simulator.main --ticks 3 --interval 0 --seed 42` komutunu verin.

## Fırat pilotunu çalıştırma

Komutları depo kökünden çalıştırın. Python 3.12 ile işletim sisteminize
uygun sanal ortamı oluşturun.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux**

```sh
python3.12 -m venv .venv
. .venv/bin/activate
```

Her iki sistemde de [bağımlılıkları](../requirements-sumo.txt) kurun.
SUMO ve netconvert sürümlerinin 1.29.0 olduğunu kontrol edin.

```sh
python -m pip install -r requirements-sumo.txt
sumo --version
netconvert --version
python -m simulator.sumo.run --help
```

**Ağ hazırsa** `build/firat-v2/map.net.xml` dosyasıyla doğrudan koşuya geçin.
Git dışında tutulan bu dosya yoksa yeni veya boş bir dizine ağı indirin
ve dönüştürün. Güncel OSM kesiti zamanla değişebilir. Arşivlenmiş bir
kesit için [çevrimdışı hazırlama adımlarını](../simulator/README.md) izleyin.

```sh
python -m simulator.sumo.prepare --download --output build/firat-v2
```

**Yerel koşu** için aşağıdaki komut yeterlidir. Zorunlu `--output` her
koşuda yeni veya boş bir dizin olmalıdır. İsteğe bağlı `--scenario`
verilmezse [firat-traffic.json](../simulator/sumo/firat-traffic.json) kullanılır.

```sh
python -m simulator.sumo.run --scenario simulator/sumo/firat-traffic.json --output build/run-01
```

Varsayılan koşu 180 simülasyon saniyesinde 30 kalkış planlar. İlk ölçüm
10. saniye sonunda alınır. Sonuçları `build/run-01/kpi.jsonl` içinde inceleyin.

### Senaryoyu değiştirme

JSON dosyasının bir kopyasını düzenleyip yolunu `--scenario` ile verin.

| Alan | İşlev |
| --- | --- |
| `scenario_id`, `zone_id` | Senaryoyu ve sensör bölgesini tanımlar. |
| `network` | SUMO ağının yoludur. Göreli yollar komutun çalıştığı dizinden çözülür. |
| `run.seed`, `run.start_utc` | Rastgele seçimlerin tohumu ve simülasyonun UTC başlangıcıdır. |
| `run.step_seconds`, `run.duration_seconds` | Adım ve toplam süredir. Süre adımın tam katı olmalıdır. |
| `sample_seconds` | Adımın pozitif tam katıdır ve süreyi aşamaz. Son adım her durumda kaydedilir. |
| `demand.profile` | Planlı kalkış aralığını belirler. `morning` 2 s, `evening` 3 s, `normal` 6 s, `low` 12 s kullanır. |
| `demand.interval_seconds` | İsteğe bağlı pozitif tam saniye değeri profil aralığını geçersiz kılar. |
| `demand.count` | İsteğe bağlı araç sayısıdır. En az 1, en çok süre/aralık oranının yukarı yuvarlanmış değeridir. Varsayılan üst sınırdır. |

İlk kalkış sıfırıncı saniyede planlanır. [Rota üreticisi](../simulator/sumo/demand.py)
başlangıç parçasını seçer, ardından izinli bağlantıları genişlik öncelikli
arama (BFS) ile tarar. Ulaşılabilen ilk 64 parçadan (daha azsa tümünden)
bir hedef seçer ve SUMO’nun en kısa yolunu kullanır.

### HTTP üzerinden telemetri gönderme

İlk terminalde `python -m uvicorn backend.main:app --port 8000` çalıştırın.
İkinci terminalde aynı sanal ortamı etkinleştirin ve aşağıdaki
`--endpoint` örneklerinden birini seçin.

```sh
python -m simulator.sumo.run --output build/run-batch --endpoint http://localhost:8000/api/v1/telemetry/batch
python -m simulator.sumo.run --output build/run-single --endpoint http://localhost:8000/api/v1/telemetry
```

İlk komut istekte en çok 500 olay, ikincisi bir olay gönderir.
[API kurallarına](../contracts/adr/0001-telemetry-and-api-contracts.md) göre
geçici hatalarda aynı kimlikle yeniden denenir. Gönderim başarısız olursa
yerel kayıtlar korunur ve komut hata bildirir.

## Çıktılar ve tekrarlanabilirlik

| Koşu dosyası | İçerik |
| --- | --- |
| `manifest.json` | Çözümlenmiş senaryo, ağ özeti, SUMO sürümü, koşu kimliği ve durum |
| `routes.rou.xml` | Araçlar, planlı kalkışlar ve rotalar |
| `sensors.json` | Yönlü yol parçası, sensör, bölge ve parçanın geometrik orta noktasının WGS84 konumu |
| `kpi.jsonl` | Örnek başına bir satır, boş parçalar dahil |
| `telemetry.jsonl` | Satır başına bir `traffic` olayı, HTTP’ye gönderilebilen kayıtlar |

Önce manifestte `status` değerinin `completed` olduğunu ve son KPI satırındaki
`elapsed_seconds` değerinin koşu süresine ulaştığını doğrulayın. Aynı kod,
ağ, SUMO sürümü ve senaryoyla yeni dizinde tekrar çalıştırın. İki manifestte
`net_sha256`, `sumo_version` ve `run_id` değerlerini, ardından rotaları ve
iki JSONL dosyasının içeriğini karşılaştırın.

`event_id`, koşu kimliği, sensör kimliği ve adım başlangıcının UTC
zamanından UUIDv5 ile türetilir. Aynı koşuyu tekrar göndermek aynı olay
kimliklerini üretir. [Telemetri eşlemesi](../contracts/adr/0004-traffic-simulation.md)
araç sayısını, km/sa cinsinden hızı ve hız sınırına göre yüzde hız kaybını
iletir. Hızı ölçülemeyen veya geçerli hız sınırı bulunmayan parça atlanır.

### Sekiz trafik göstergesi

| [KPI alanı](../contracts/traffic-kpi-v1.md) | Nasıl yorumlanır? |
| --- | --- |
| `active_vehicles` | Kavşak içleri dahil ağdaki araç sayısı |
| `avg_speed_mps` | Aktif araçların ortalama hızı (m/s) |
| `queue_vehicles` | Hızı 0,1 m/s altında olan araç sayısı |
| `avg_waiting_seconds` | Aktif araçların o anki kesintisiz bekleme sürelerinin ortalaması (s) |
| `total_travel_seconds` | Varan araçların fiilî yolculuk sürelerinin toplamı (s) |
| `arrived_vehicles` | Başlangıçtan beri varan araç sayısı |
| `unfinished_trips` | Henüz kalkmayanlar dahil tamamlanmamış yolculuk sayısı |
| `edges[].density_vehicles_per_km` | Yönlü yol parçasında kilometre başına araç sayısı |

Aktif araç yoksa ortalama hız ve bekleme süresi `null` olur.

## Testler

[CI](../.github/workflows/ci.yml) genel testleri ve gerçek SUMO ile çevrimdışı
uçtan uca denetimi çalıştırır. İkinci komut yalnızca trafik akışını sınar.
SUMO paketi eksikse bu test atlanır.

```sh
python -m pytest -v tests/
python -m pytest -v tests/test_traffic_e2e.py
```

## README GIF'leri

Hazır `build/firat-v2/` ağıyla, depo kökünden bir kez kurun:

```sh
python -m pip install -r requirements-gifs.txt
python -m playwright install chromium
```

Sonra tek komutla dört GIF yeniden üretilir:

```sh
python -m scripts.readme_gifs
```

Tek GIF için sonuna `tekrar`, `isik`, `ambulans` veya `ring` ekleyin. Harita GIF'i
gerçek ekrandan çekilir; harita altlığı için internet gerekir.
