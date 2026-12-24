# Fırat Üniversitesi pilot yol ağı (v2)

Bu rapor güncel **v2** ağını (`build/firat-v2/`) anlatır. Ağ, 20 Aralık 2026
tarihli [OpenStreetMap kesitinden](https://www.openstreetmap.org/#map=14/38.681/39.1835)
üretildi. Sayılar 24 Aralık 2026'da [analiz komutuyla](../simulator/README.md)
yeniden alındı.

İlk (v1) ağda servis yolları yoktu ve sinyaller yalnızca iki komşulu
düğümlerdeydi. v2, [ADR-0003](../contracts/adr/0003-signal-topology.md) uyarınca
servis yollarını ve yaklaşım sinyali eşlemelerini ekler. v1 sayıları artık
geçerli değildir. Eski rapor Git geçmişinde durur.

![Pilot yol ağı ve trafik ışıkları](images/harita.png)

© OpenStreetMap contributors. Harita [görsel betiğiyle](../scripts/readme_images.py) üretilir.

## Yollar ve bağlantılar

| Ölçüm | Sonuç |
| --- | ---: |
| OSM'de `highway` etiketli yol nesnesi | 1.514 |
| SUMO'da yönlü yol parçası | 6.331 |
| Yönlü uzunluk | 489,154 km |
| Yol uçlarındaki farklı düğümler | 2.619 |
| Kavşak adayı (en az üç farklı komşu) | 2.096 |
| Üç / dört / beş farklı komşusu olan düğümler | 1.787 / 302 / 7 |
| Yönler göz ardı edildiğinde bağlı bileşen sayısı | 10 |
| En büyük bileşendeki düğümler | 2.577 |

OSM'de en yaygın üç sınıf `residential` (832), `service` (341) ve `tertiary`
(100). SUMO'da 3.990 parça `residential`, 982 parça `service`, 588 parça
`tertiary` sınıfındadır.

Uzunluk, her parçada ilk otomobil şeridinin bir kez toplanmasıyla bulunur.
Karşı yön ayrı sayılır. Bu yüzden fiziksel yol uzunluğundan farklıdır. Sınır
filtresi kesişen yolları tam olarak kırpmaz.

## Sinyaller

OSM yanıtındaki 13 `highway=traffic_signals` düğümünden 10'u pilot sınırının
içindedir. SUMO ağında 14 sinyal denetleyicisi vardır:

- **10 ışıklı araç kavşağı** (haritada K1–K10). Yaklaşım sinyalleri, bağlı
  oldukları kavşakla birleştirilmiştir.
- **4 ışıklı yaya geçidi düğümü** (Y1–Y4), Elazığ–Keban yolu üzerinde.

Kimlikler ve konumlar [sinyaller.json](images/sinyaller.json) dosyasındadır.
Bu eşleme sahada doğrulanmadı. Gerçek faz süreleri elimizde yoktur. SUMO'daki
süreler `netconvert` tarafından üretilmiştir.

## Dönüşüm uyarıları ve tekrar kontrolü

- `netconvert` 73 bağlantının hızını dönüş yarıçapı nedeniyle düşürdü.
- `sumo -c build/firat-v2/run.sumocfg` sıfır araçla hatasız tamamlandı. Bu
  yalnızca ağın yüklendiğini gösterir.
- [Kavşak geçiş testi](../tests/verify_sumo_pilot.py) her ışıklı kavşaktan bir
  test aracı geçirir ve 24 Aralık 2026'da geçti.

**Sentetik talep sınırlaması:** Varsayılan senaryonun dört profilinde hiçbir
araç rotası ışıklı bir noktadan geçmiyor
([ölçüm özeti](images/profil-ozeti.json)). Bu talep modeli ışık yönetimini
karşılaştırmaya elverişli değildir.

Kaynak [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright).
İstek `https://api.openstreetmap.org/api/0.6/map?bbox=39.155,38.663,39.212,38.699`
adresine yapıldı. Ham XML ve üretilen ağ Git dışındadır.

| Dosya (`build/firat-v2/`) | SHA-256 |
| --- | --- |
| `map.osm` | `9e25ce32c89ec68105fe31d7b8c25a7c89c332d95db5a94e71e6f8326c4ffa6e` |
| `map.net.xml` | `827c719e238165dea2412611c4bdd5445513615893929aa1761be1dca9c7c0fd` |
| `run.sumocfg` | `580c04428efa01a295c4409f4a275dedb29985a6d08b69f04c12edde05ee3d84` |

Canlı sorgu tekrarlandığında sunucu üstbilgisi veya harita içeriği değişebilir.
Bu deneyi tekrarlamak için kaynak XML'i ve `manifest.json` dosyasını saklayın.
