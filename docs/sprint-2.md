# Sprint 2 mühendislik raporu · 22–23 Aralık 2026

[PR #3 — Fırat Üniversitesi trafik simülasyonu ve TraCI telemetrisi](https://github.com/kdemirwarehouse/CityMind/pull/3)

## Kapsam ve kararlar

Fırat Üniversitesi pilotunda aynı yol ağı üzerinde dört sentetik talep
profilini çalıştırdık. Tohumlu rota üretimi, izinli dönüşleri izleyerek
genişlik öncelikli aramada erişilen ilk 64 hedef arasından seçim yapar.
TraCI sürücüsü her adımda kalkış ve varışları takip eder.

[ADR-0004](../contracts/adr/0004-traffic-simulation.md) uyarınca ağ genelindeki
[KPI’ları](../contracts/traffic-kpi-v1.md) yerel dosyada tuttuk. Böylece boş
yol parçalarını ve yolculuk sayaçlarını korurken mevcut telemetri şemasını
değiştirmedik. HTTP üzerinden yalnızca geçerli trafik olayları gönderilir.
Tekrar denemelerde aynı olay kimliği kullanılır.

## Değişen dosyalar

| Alan | Dosyalar |
| --- | --- |
| Sözleşmeler | `contracts/adr/0004-traffic-simulation.md`, `contracts/traffic-kpi-v1.md` |
| Talep ve senaryo (`simulator/sumo/`) | `scenario.py`, `firat-traffic.json`, `demand.py` |
| Koşu ve ölçüm (`simulator/sumo/`) | `runtime.py`, `driver.py`, `measurements.py`, `run.py` |
| Testler (`tests/`) | `test_traffic_unit.py`, `test_traffic_measurements.py`, `test_traffic_delivery.py`, `test_traffic_e2e.py` |
| Kurulum ve CI | `requirements-sumo.txt`, `.github/workflows/ci.yml` |
| Belgeler | `README.md`, `simulator/README.md`, `docs/sprint-2.md` |

Uzman görevlerinde bu ortamda kullanılabilen Codex `spawn_agent` aracını
ve GPT-6.3 Astra modelinin `xhigh`, `high`, `low` düzeylerini kullandık.
Çalışma alanında tanımlı `invoke_subagent` ve Gemini modelleri bu ortamda bulunmuyordu.

## Doğrulama ve pilot sonuçları

Windows, Python 3.12.10 ve SUMO 1.29.0 ortamında başlangıçtaki 79 teste
28 test ekledik. Bunların 16’sı birim, 8’i ölçüm, 2’si teslimat ve 2’si
uçtan uca testtir. **107 testin tamamı** ve ayrıca pilot ağındaki kavşak
geçiş testi geçti. Linux üzerinde [Verify & Tests ve E2E](https://github.com/kdemirwarehouse/CityMind/actions/runs/51258039894)
başarılı oldu. İlk iş prototipi SUMO kurmadan sınadı. İkinci iş gerçek
SUMO motorunu yerel test ağında çalıştırdı.

Fırat v2 ağının SHA-256 özeti
`827c719e238165dea2412611c4bdd5445513615893929aa1761be1dca9c7c0fd`.
Tüm koşularda tohum 42, süre 180 s, adım 1 s ve örnekleme aralığı 10 s idi.

| Profil | Planlanan | Varan | Sonda aktif | Olay | Varanların toplam süresi (araç·s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `normal` | 30 | 22 | 8 | 90 | 724 |
| `low` | 15 | 12 | 3 | 35 | 370 |
| `morning` | 90 | 72 | 18 | 260 | 2521 |
| `evening` | 60 | 47 | 13 | 183 | 1725 |

Normal profilde 170 yönlü yol parçasını izledik ve 18 KPI örneği aldık.
İki koşunun `routes.rou.xml`, `sensors.json`, `manifest.json`, `kpi.jsonl`
ve `telemetry.jsonl` dosyaları bayt düzeyinde eşleşti. FastAPI TestClient
ile tekil ve toplu teslimatı iki bağımsız depoda sınadık. Her iki depoda
da `GET /api/v1/telemetry/latest` ile okunan 90 olay kimliği yerel kayıtlarla eşleşti.

## Tekrar çalıştırma ve sınırlamalar

[Kurulum ve ağ hazırlığı](../README.md) sonrasında depo kökünde çalıştırın.
Her koşu için yeni veya boş bir çıktı dizini seçin.

```sh
python -m pytest -q tests/
python -m pytest -q tests/verify_sumo_pilot.py
python -m simulator.sumo.run --scenario simulator/sumo/firat-traffic.json --output build/sprint-2-normal
```

Diğer profiller için [senaryonun](../simulator/sumo/firat-traffic.json)
kopyasında `demand.profile` değerini değiştirin. Projede `build/firat-v2/`
altındaki [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright)
verileri ve türetilen ağ Git dışında tutulur. Yeni indirmelerde ağ değişebilir.

Sentetik talep gerçek kampüs yoğunluğunu temsil etmez. Toplam süre yalnızca
varan araçları kapsar ve araç sayısına bağlıdır. Bu değer tek başına
profillerin trafik verimliliğini karşılaştırmaya yetmez. TestClient deneyi
gerçek ağ gecikmesini ölçmez.
