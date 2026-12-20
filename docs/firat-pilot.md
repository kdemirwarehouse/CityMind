# Fırat Üniversitesi pilot yol ağı

20 Aralık 2026 tarihli [OpenStreetMap kesitinden](https://www.openstreetmap.org/#map=14/38.681/39.1835)
üretilen otomobil ağında **1.700 kavşak adayı** var. Bunların 1.699'u pilot
dikdörtgeninin içinde. SUMO'nun oluşturduğu 14 sinyalli düğümün tümü iki
komşulu. Bu veriden kaç fiziksel kavşağın ışıkla yönetildiği çıkarılamıyor.

## Yollar ve bağlantılar

| Ölçüm | Sonuç |
| --- | ---: |
| OSM'de `highway` etiketli yol nesnesi | 1.514 |
| SUMO'da yönlü yol parçası | 5.441 |
| Yönlü uzunluk | 425,879 km |
| Yol uçlarındaki farklı düğümler | 2.325 |
| Üç / dört / beş farklı komşusu olan düğümler | 1.419 / 274 / 7 |
| Yönler göz ardı edildiğinde bağlı bileşen sayısı | 8 |
| En büyük bileşendeki düğümler | 2.282 |

OSM'de en yaygın üç sınıf `residential` (832), `service` (341) ve `tertiary`
(100). SUMO'da 4.023 parça `residential`, 618 parça `tertiary`, 433 parça
`secondary` sınıfında. SUMO 1.29.0 varsayılan tip eşlemesi ve `passenger`
filtresiyle hiçbir `service` parçası kalmadı. Kampüs içi erişimi ve ring
güzergâhını değerlendirmeden önce servis yollarının erişim etiketleri incelenmeli.

[Analiz komutu](../simulator/README.md) kavşak içi bağlantıları dışarıda bırakır.
Her parçada ilk şeridin uzunluğunu bir kez toplar ve karşı yönü ayrı sayar.
Bu yüzden uzunluk, fiziksel yol merkez çizgilerinin toplamından farklıdır.
Sınır filtresi kesişen yolları tam olarak kırpmaz. Ek konum kontrolünde
2.325 yol ucu kimliğini OSM düğümleriyle eşleştirip koordinatları
[pilot sınırı](../simulator/sumo/pilot.json) ile karşılaştırdık. 2.216 düğüm
içeride kaldı. Kavşak derecesini hesaplarken sınır ötesi komşuları koruduk.

## Sinyaller

OSM yanıtındaki 13 `highway=traffic_signals` düğümünden 10'u sınır içinde.
Bu 10 kimliğe Elazığ–Keban yolu üzerindeki iki yaya geçidinin
(`1396845129`, `1396845130`) dört `crossing=traffic_signals` düğümü
eklendiğinde SUMO'daki 14 denetleyici kimliği birebir elde ediliyor.
Hepsinin denetlediği en az bir bağlantı var.

| İncelenecek çevre | OSM trafik sinyali düğümleri |
| --- | --- |
| Yunus Emre Bulvarı, Yahya Kemal Caddesi ve Prof. Dr. Necmettin Erbakan Bulvarı | `1131168473`, `3807169315`, `3807169316` |
| Atatürk Bulvarı ve Malatya Caddesi bağlantıları | `4360031770`, `4364549740`, `6581323106`, `6583702190` |
| İmam Efendi Bulvarı, Beyzade Efendi Bulvarı ve Malatya Caddesi | `4364549705`, `4364549706`, `4364549707` |

Bu gruplar saha kontrolü için yakınlıklarına göre ayrıldı. Ortak bir
denetleyici veya gerçek faz planı varsayılmadı. [ADR-0002](../contracts/adr/0002-geospatial-foundation.md)
uyarınca sinyal tahmini kapalıydı. En az üç komşulu düğümlerle sinyal
düğümlerinin kesişimi boş. Yaklaşım kollarındaki ışıklar, bağlı oldukları
kavşak merkezinden ayrı birer OSM düğümü olarak işlenmiş olabilir.

## Dönüşüm uyarıları ve tekrar kontrolü

- `netconvert`, `2203356515` ve `8220765168` düğümlerinde U dönüşü belirsizliği
  bildirdi. Yedi keskin dönüş işaretledi ve 72 bağlantının hızını dönüş
  yarıçapına göre düşürdü.
- Sınır dışındaki `6586033393` için kontrol edilecek bağlantı bulunamadığından
  sinyal programı kurulmadı. Ağa bağlanamayan bir toplu taşıma durağı elendi.
- Windows ve Python 3.12.10 üzerinde SUMO 1.29.0, tohum 42 ve 1 saniyelik
  adımlarla 3.600 saniyeye ulaştı. Araç sayısı sıfırdı. Ağ yükleme ve zaman
  ilerlemesi doğrulandı. Rota erişilebilirliği ve trafik akışı ölçülmedi.

Kaynak [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright).
İstek `https://api.openstreetmap.org/api/0.6/map?bbox=39.155,38.663,39.212,38.699`
adresine yapıldı. Ham XML ve üretilen ağ yerelde `build/firat/` altındadır.
Bu çalışmadaki dosyaların SHA-256 özetleri aşağıdadır.

| Dosya | SHA-256 |
| --- | --- |
| `map.osm` | `9e25ce32c89ec68105fe31d7b8c25a7c89c332d95db5a94e71e6f8326c4ffa6e` |
| `map.net.xml` | `2f1adb3388328f1925ea2dba8babdb1ceba83b86ff3a9c766d6ad49aa5b6b5cf` |
| `run.sumocfg` | `580c04428efa01a295c4409f4a275dedb29985a6d08b69f04c12edde05ee3d84` |

Aynı XML ile çevrimdışı dönüşümde üç özet de eşleşti. Canlı sorgu
tekrarlandığında sunucu üstbilgisi veya harita içeriği değişebilir.
Bu deneyi tekrarlamak için kaynak XML'i ve `manifest.json` dosyasını saklayın.
