# CityMind

CityMind, kentsel hareketliliği simüle etmek ve farklı trafik senaryolarının
etkisini ölçmek için geliştirilen bir akıllı şehir prototipidir. İlk pilot,
Elazığ’daki Fırat Üniversitesi ve çevresini kapsar. **Yol coğrafyası
OpenStreetMap’ten gelir, araç talebi sentetiktir.** Sonuçlar kampüsün
gözlemlenmiş trafik yoğunluğunu göstermez.

## Şu ana kadar yapılanlar

**Ana soru:** Fırat kampüsü çevresinde trafik ışıklarını daha akıllı
yönetirsek bekleme süresi azalır mı?

**Simülasyondaki cevap: evet.** Kuyruğa göre değişen ışık, sabit süreli ışığa
kıyasla dört talep profilinin hepsinde ortalama beklemeyi azalttı. Bu, sahada
da aynı sonucun alınacağını göstermez: talep sentetiktir ve sabit süreler
gerçek faz süreleri değil, SUMO'nun ürettiği sürelerdir.

**Pekiştirmeli öğrenme (RL) basit kuraldan iyi olmadı.** RL de sabit süreliyi
geçti, ancak dört profilin hepsinde ortalama beklemesi kuyruk kuralından
yüksek kaldı.

### Işık kontrolü karşılaştırması

![Sabit süreli, kuyruğa göre ve RL ile ışık kontrolünün bekleme, kuyruk, varan ve yarım kalan yolculuk grafikleri](docs/images/sinyal-karsilastirma.png)

10 tohumun ortalaması; parantez içi sabit süreliye göre farktır.
**Trafik talebi sentetiktir.** © OpenStreetMap contributors.

<!-- sinyal-tablosu:basla -->
| Profil | Yöntem | Bekleme (s) | Duran araç | Varan | Yarım kalan |
| --- | --- | ---: | ---: | ---: | ---: |
| `low` | Sabit süreli | 13.3 | 1.1 | 50.9 | 24.1 |
| `low` | Kuyruğa göre | 5.3 (-60%) | 0.5 (-59%) | 51.6 (+1%) | 23.4 (-3%) |
| `low` | Pekiştirmeli öğrenme | 5.6 (-58%) | 0.5 (-58%) | 51.4 (+1%) | 23.6 (-2%) |
| `normal` | Sabit süreli | 13.8 | 2.3 | 102.4 | 47.6 |
| `normal` | Kuyruğa göre | 5.0 (-64%) | 0.8 (-63%) | 104.2 (+2%) | 45.8 (-4%) |
| `normal` | Pekiştirmeli öğrenme | 5.3 (-62%) | 0.9 (-61%) | 103.9 (+1%) | 46.1 (-3%) |
| `evening` | Sabit süreli | 15.2 | 5.1 | 202.0 | 98.0 |
| `evening` | Kuyruğa göre | 5.1 (-67%) | 1.7 (-66%) | 207.9 (+3%) | 92.1 (-6%) |
| `evening` | Pekiştirmeli öğrenme | 6.4 (-58%) | 2.1 (-58%) | 207.5 (+3%) | 92.5 (-6%) |
| `morning` | Sabit süreli | 18.1 | 9.1 | 296.3 | 153.7 |
| `morning` | Kuyruğa göre | 9.1 (-50%) | 4.6 (-50%) | 302.0 (+2%) | 148.0 (-4%) |
| `morning` | Pekiştirmeli öğrenme | 9.6 (-47%) | 4.8 (-47%) | 301.1 (+2%) | 148.9 (-3%) |
<!-- sinyal-tablosu:bitir -->

Dikkat edilmesi gerekenler:

- `morning` profilinde kural ve RL, sabit süreliye göre 10 tohumun 8'inde daha
  iyi, 2'sinde daha kötüdür.
- RL, tohum tohum bakıldığında kuyruk kuralını `low` profilinde 10 tohumun
  1'inde, `normal` ve `evening` profillerinde 2'sinde geçti; `morning`
  profilinde hiçbirinde geçemedi.
- RL tablosu bir kez, önceden sabitlenen ayarlarla 120 koşuda eğitildi
  (tohum 101-220). Sonuç görüldükten sonra ayar değiştirilmedi
  ([ADR-0009](contracts/adr/0009-rl-signal-control.md)).
- Varan araç sayısındaki artış küçüktür. 900 saniye sonunda yolda olan
  araçlar "yarım kalan" sayılır.
- Kural 10 s en az yeşil ve 6 s sarı süresini korur. Yaya fazı modellenmedi.
- Işıkların varlığı OSM kaydına dayanır, [sahada doğrulanmadı](docs/asama-3-kavsak-listesi.md).

Yöntem ve sabitlenen ölçüm düzeni [ADR-0008](contracts/adr/0008-signal-control-comparison.md)
içindedir. Yeniden üretmek için (ilk komut yalnızca tabloyu baştan eğitmek
istenirse gerekir):

```sh
python -m simulator.sumo.train
python -m simulator.sumo.compare
python -m scripts.signal_report
```

### Kampüs ring hattı

**Ring ne sıklıkla kalkarsa yolcu ne kadar bekler?** Modellenen turda bekleme,
sefer aralığının yaklaşık yarısıdır. Sık sefer beklemeyi kısaltır ama daha çok
araç ister. **Işık yöntemi ring süresini ve yolcu beklemesini değiştirmedi**;
yalnızca diğer araçların beklemesini azalttı.

![Modellenen kampüs ring güzergâhı ve durakları](docs/images/ring-hatti.png)

![Sefer sıklığına göre yolcu beklemesi, tur süresi ve diğer araçların beklemesi](docs/images/ring-sonuclari.png)

<!-- ring-tablosu:basla -->
| Sefer sıklığı | Işık | Durakta bekleme (dk) | Araçta süre (dk) | Ring turu (dk) | Gereken araç |
| --- | --- | ---: | ---: | ---: | ---: |
| 5 dk'da bir | Sabit süreli | 2.5 | 10.2 | 30.0 | 7 |
| 5 dk'da bir | Kuyruğa göre | 2.5 | 10.2 | 30.0 | 7 |
| 10 dk'da bir | Sabit süreli | 5.0 | 10.5 | 30.4 | 4 |
| 10 dk'da bir | Kuyruğa göre | 5.0 | 10.5 | 30.4 | 4 |
| 15 dk'da bir | Sabit süreli | 7.6 | 10.4 | 30.2 | 3 |
| 15 dk'da bir | Kuyruğa göre | 7.6 | 10.4 | 30.2 | 3 |
<!-- ring-tablosu:bitir -->

10 tohum ortalaması; "gereken araç" tohumlar arasındaki en büyük değerdir.

- **Gerçek olan:** durak adları ve konumları (© OpenStreetMap contributors),
  durak sırası ([2024 tarihli haber](https://www.elazigfirat.com/haber/19452482/elazig-firat-universitesi-otobus-saatleri-ve-guzergahi-ne-sekilde)).
- **Varsayım:** sefer sıklığı, yolcu sayısı (10 saniyede bir), kapasite (80),
  trafik ve duraklar arası yol. Resmi güzergâh ve tarife bulunamadı.
- İlk denemelerde otobüsler simülasyonda kilitlendi; o sonuçlar kullanılmadı.
  Yapılan iki düzeltme [ADR-0010](contracts/adr/0010-campus-ring-line.md) içindedir.

Yeniden üretmek için (bilgisayara göre 40 dakika veya daha uzun sürebilir):

```sh
python -m simulator.sumo.ring
python -m scripts.ring_report
```

### Harita ekranı

![Yol yoğunluğu, göstergeler ve anomali listesi olan harita ekranı](docs/images/dashboard.png)

`morning` profilli gerçek bir koşunun son anı (tohum 42). **Trafik talebi
sentetiktir.** Bu koşuda anomali uyarısı çıkmadı. © OpenStreetMap contributors.
Çalıştırma adımları [ekran belgesindedir](dashboard/README.md).

### Tekrar oynatma

![Zaman çubuğuyla tekrar oynatılan koşunun harita ekranı](docs/images/tekrar-oynatma.png)

`morning` profilli, ana yollar arası (`arterial`) talepli 900 saniyelik gerçek bir
SUMO koşusunun 90 örneğinden 71.'si (tohum 42). **Trafik talebi sentetiktir.**
© OpenStreetMap contributors. Kullanımı [ekran belgesindedir](dashboard/README.md).

### Yol ağı ve ışıklar

![Fırat Üniversitesi çevresindeki yol ağı ve trafik ışıkları](docs/images/harita.png)

© OpenStreetMap contributors. Işıklı noktaların kimlikleri
[sinyaller.json](docs/images/sinyaller.json) dosyasındadır. Konumlar sahada
doğrulanmadı. Ayrıntılar [pilot raporunda](docs/firat-pilot.md).

![sumo-gui: kuyruk kuralıyla yönetilen kavşak grubu](docs/images/sumo-gui.png)

`sumo-gui` görüntüsü: kuyruk kuralıyla yönetilen C grubu (K8–K10) çevresi.
Kırmızı ve yeşil çizgiler ışıkların o anki durumudur; araçlar 3 kat büyük
çizilmiştir. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.
Yeniden almak için (masaüstü oturumu gerekir): `python -m scripts.gui_snapshot`.

### Dört talep profili

![Dört talep profilinde araç sayısı, kuyruk ve ortalama bekleme](docs/images/profiller.png)

**Trafik talebi sentetiktir.** Bu bölüm kısa yolculuklu eski talep modelini
(`local`) gösterir. Araç sayısı profille birlikte artıyor, ancak
**kuyruk ve bekleme bütün örneklerde sıfır.** Bu, kampüs çevresinde bekleme
olmadığı anlamına gelmez. Mevcut talep modelinde yolculuklar çok kısa kalıyor
ve hiçbir rota ışıklı bir noktadan geçmiyor. Bu yüzden ışık karşılaştırması
ana yollar arası uzun yolculuklar (`arterial`) kullanır. Grafiklerin sayıları
[profil-ozeti.json](docs/images/profil-ozeti.json) dosyasındadır.

Görselleri aynı ağ ve SUMO sürümüyle yeniden üretmek için:

```sh
python -m pip install -r requirements-docs.txt
python -m scripts.readme_images
```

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

1. `netconvert`, [OSM yol ağını](contracts/adr/0002-geospatial-foundation.md)
   ve [sinyal eşlemelerini](contracts/adr/0003-signal-topology.md) SUMO ağına dönüştürür.
2. Senaryo binek araçlarının kalkışlarını ve rotalarını belirler.
   [TraCI adaptörü](contracts/sumo-adapter-v1.md) SUMO’yu adım adım çalıştırır.
   [Koşu yöneticisi](simulator/sumo/run.py) yerel göstergeleri (KPI) ve
   sensör olaylarını ayrı dosyalara yazar.
3. İsteğe bağlı [FastAPI backend](backend/README.md), [telemetri v1](contracts/telemetry_schema.json)
   olaylarını doğrular, sınırlı bellekte tutar ve REST API üzerinden sunar.
   Her yeni olay [ML modülünden](ml/README.md) geçer. Son gözlemlerin eğiliminden
   belirgin sapan değerler `GET /api/v1/anomalies` ucunda görünür
   ([ADR-0005](contracts/adr/0005-inline-anomaly-detection.md)).

   Sentetik veride ölçülen yakalama ve yanlış alarm sayıları
   [ML belgesindedir](ml/README.md); gerçek sensör başarımını göstermez.

[Bağımsız sensör simülatörü](simulator/README.md) trafik, hava kalitesi ve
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

Her iki sistemde de [bağımlılıkları](requirements-sumo.txt) kurun.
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
kesit için [çevrimdışı hazırlama adımlarını](simulator/README.md) izleyin.

```sh
python -m simulator.sumo.prepare --download --output build/firat-v2
```

**Yerel koşu** için aşağıdaki komut yeterlidir. Zorunlu `--output` her
koşuda yeni veya boş bir dizin olmalıdır. İsteğe bağlı `--scenario`
verilmezse [firat-traffic.json](simulator/sumo/firat-traffic.json) kullanılır.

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

İlk kalkış sıfırıncı saniyede planlanır. [Rota üreticisi](simulator/sumo/demand.py)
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
[API kurallarına](contracts/adr/0001-telemetry-and-api-contracts.md) göre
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
kimliklerini üretir. [Telemetri eşlemesi](contracts/adr/0004-traffic-simulation.md)
araç sayısını, km/sa cinsinden hızı ve hız sınırına göre yüzde hız kaybını
iletir. Hızı ölçülemeyen veya geçerli hız sınırı bulunmayan parça atlanır.

### Sekiz trafik göstergesi

| [KPI alanı](contracts/traffic-kpi-v1.md) | Nasıl yorumlanır? |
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

[CI](.github/workflows/ci.yml) genel testleri ve gerçek SUMO ile çevrimdışı
uçtan uca denetimi çalıştırır. İkinci komut yalnızca trafik akışını sınar.
SUMO paketi eksikse bu test atlanır.

```sh
python -m pytest -v tests/
python -m pytest -v tests/test_traffic_e2e.py
```

## Yol haritası

Gelecek aşamalarda gerçek ring tarifesi ve yolcu sayımı, 3B görüntüleme ve yeniden
oynatma (replay) hedefleniyor.

## Harita verisi

[© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright).
Türetilen veri tabanını paylaşırken atfı ve aynı lisans koşullarını koruyun.
