# ADR-0008 — Sinyal kontrolü karşılaştırması

**Kabul edildi · 2026-12-24**

## Soru

Fırat kampüsü çevresinde ışıklar kuyruğa göre yönetilirse bekleme azalır mı?

## Talep

[ADR-0004](0004-traffic-simulation.md) talebi (`local`) kısa yolculuklar
üretir ve hiçbir aracı ışıktan geçirmez. Senaryonun `demand` nesnesine isteğe
bağlı `pattern` eklenir. Varsayılan `local` davranışı değişmez.

- `arterial`: başlangıç ve bitiş `trunk`, `primary`, `secondary`, `tertiary`
  yollarından seçilir. Kuş uçuşu uzaklık en az `min_trip_m` (1500 m) olmalıdır.
  Rota SUMO'nun en kısa yoludur.
- Talep **sentetiktir**. Sayım verisine dayanmaz.

## Yöntemler

Her ikisi de aynı ağı, aynı rota dosyasını ve aynı SUMO tohumunu kullanır.

1. **Sabit süreli:** `netconvert`'in ürettiği program değiştirilmeden çalışır.
   Bu süreler sahadaki gerçek süreler değildir.
2. **Kuyruğa göre kural:** aynı fazlar, yalnızca yeşilin ne zaman biteceği
   değişir. Her saniye:
   - Yeşil 10 saniyeden kısaysa beklenir.
   - Kırmızıda bekleyen araç yeşildekinden fazlaysa sıradaki faza geçilir.
   - Yeşil 60 saniyeye ulaştıysa ve kırmızıda bekleyen varsa geçilir.
   - Kuyruk, durma çizgisinden geriye 100 m içindeki duran araç sayısıdır.

Sarı fazlar ağdaki süresiyle (6 s) aynen çalışır. Yaya geçidi ışıklarına
(Y1–Y4) dokunulmaz. Araç kavşaklarında modellenmiş yaya fazı yoktur; 10 s en
az yeşil bunun yerine geçmez, yalnızca çok kısa yeşili önler. Gerçek
uygulamada yaya süreleri ayrıca hesaplanmalıdır.

## Ölçüm düzeni

Sonuçlar görülmeden sabitlenmiştir:

- Süre 900 s, adım 1 s, tohumlar 1-10.
- Profillerin dördü de raporlanır (`low`, `normal`, `evening`, `morning`).
- Ölçütler, araç başına ortalama bekleme süresi, ağdaki ortalama duran araç
  sayısı (kuyruk), varan araç ve yarım kalan yolculuktur. Bekleme, koşu
  bitiminde yolda olan araçları da kapsar.
- Kural değerleri (10 s, 60 s, 100 m) ayarlanmadan kullanılır. Sonuç kötüyse
  olduğu gibi yazılır.

## Sınırlar

Her ışık tek başına karar verir; dönel kavşağın girişleri arasında eşgüdüm
yoktur. Işıkların varlığı OSM kaydına dayanır, sahada doğrulanmamıştır.
