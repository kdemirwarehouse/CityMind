# ADR-0007 — Harita ekranı için okuma uçları

**Kabul edildi · 2026-12-24**

## Bağlam

Harita ekranı yol yoğunluğunu, anomali uyarılarını ve temel göstergeleri
gösterecek. Telemetride yol geometrisi, anomali kaydında konum yoktur.
`telemetry/latest` sensör başına son değeri vermez.

## Karar

Mevcut uçlar ve telemetri v1 değişmez. Üç salt okunur uç eklenir. Şemaları
[telemetry_schema.json](../telemetry_schema.json) içindedir.

| Uç | İçerik |
| --- | --- |
| `GET /api/v1/map/roads` | SUMO ağından üretilen yol parçaları (GeoJSON). Her parça `sensor_id`, `edge_id`, `length_m` taşır. |
| `GET /api/v1/map/traffic` | Trafik sensörü başına son ölçüm ve toplam göstergeler |
| `GET /api/v1/map/alerts` | Konumu eklenmiş anomaliler |

- "Şu an", duvar saati değil **veri zamanıdır** ve **bölge başına** hesaplanır:
  kaynakların saatleri farklıdır, birinin yeni verisi ötekini gizlememelidir.
  Varsayılan olarak her bölgenin yalnızca en yeni trafik damgasını taşıyan
  ölçümleri gösterilir (`max_age_seconds` = 0,
  en çok 3600). Daha geniş bir pencere, hareket eden aracı eski parçalarında da
  sayar.
- Yoğunluk ekranda `vehicle_count / (length_m / 1000)` (araç/km) olarak
  hesaplanır. Şerit sayısı hesaba katılmaz.
- Ortalama hız araç sayısıyla ağırlıklıdır. Araç yoksa `null`.
- Konumu belleğinden düşmüş olayın anomalisi uyarı listesine alınmaz.
- Yol dosyası `CITYMIND_ROADS_GEOJSON` ile verilir (varsayılan
  `build/firat-v2/roads.geojson`). Dosya yoksa `503` döner.
- Kuyruk ve bekleme telemetri v1'de bulunmadığından ekranda gösterilmez
  ([ADR-0004](0004-traffic-simulation.md)).

## Ekran teknolojisi

Leaflet ve derleme adımı olmayan HTML/JavaScript. Dosyalar `dashboard/`
altındadır ve FastAPI `/dashboard/` yolunda sunar. Altlık OpenStreetMap
karolarıdır. React/Vite, Node ve derleme adımı gerektirdiği için seçilmedi.
