# ADR-0004 — SUMO trafik koşusu ve ölçümlerin ayrılması

**Kabul edildi · 2026-12-22 · citymind-architect**

## Bağlam

Fırat pilotunda aynı yol ağı üzerinde farklı araç taleplerini karşılaştırmak
istiyoruz. [Telemetri v1](../telemetry_schema.json) bir sensörün ölçümünü
taşır. Yolculuk süreleri tüm koşuya aittir. Boş yol parçalarında ise
telemetrinin gerektirdiği ortalama hız ölçülemez.

## Karar

1. `simulator/sumo/` önceden hazırlanmış ağı ve JSON senaryosunu kullanır.
   [Ağ dönüşümü](0002-geospatial-foundation.md) ve [sinyal eşlemesi](0003-signal-topology.md)
   korunur. Sabit tohumla üretilen yolculuklar `routes.rou.xml` dosyasında
   saklanır. Talep sentetiktir. Deneyi tekrarlamak için senaryo ve rotalar
   korunur. Koşu manifestine SUMO sürümü, ağ dosyasının SHA-256 özeti,
   tohum, UTC başlangıcı, adım, süre ve örnekleme aralığı kaydedilir.
   HTTP erişim bilgileri koşu dosyalarının dışında tutulur.
2. TraCI sürücüsü [adaptör v1](../sumo-adapter-v1.md) üzerinden her adımda
   yönlü yol ölçümlerini döndürür. Koşu içindeki araç ve yolculuk takibi
   `TrafficSample` imzasını değiştirmez. Koordinatör aynı simülasyon
   saatinden iki dosya üretir. [`kpi.jsonl`](../traffic-kpi-v1.md) boş
   parçaları ve tüm ağın göstergelerini korur. `telemetry.jsonl` yalnızca
   şemaya uyan `traffic` olaylarını içerir.
3. Sensör haritası izlenen `edge_id` değerini `sensor_id`, `zone_id` ve
   WGS84 konumuyla eşler. Parçanın ortalama hızı `v` ve hız sınırı `v_limit`
   m/s cinsindendir. Olayda `vehicle_count` aynen aktarılır,
   `avg_speed_kmh = 3.6 × v` ve `congestion_index = 100 × max(0, 1 − v / v_limit)`
   kullanılır. İndeks, hız sınırına göre hız kaybını yüzde olarak ifade eder.
   Hız ölçülememişse veya hız sınırı geçersizse olay atlanır. Geçerli sınır
   sonlu ve pozitif bir sayıdır. Ölçülen sıfır hız geçerlidir ve indeks 100 olur.
4. HTTP gönderimi isteğe bağlıdır. Koordinatör mevcut `post_events` işlevini
   senkron çağırır ve sonucunu bekler. [ADR-0001](0001-telemetry-and-api-contracts.md)
   uyarınca yığın başına en çok 500 olay gönderilir. Geçici hatalarda aynı
   `event_id` ile sınırlı yeniden deneme yapılır, `422` yinelenmez.
   Gönderim hatası çağırana bildirilir. Motor hatasında adım tekrarlanmaz,
   sürücü her çıkışta kapatılır. Süreye ulaşmamış bir koşunun son satırı
   nihai sonuç olarak yorumlanamaz.

## Alternatifler ve sonuçlar

KPI alanlarını trafik olayına eklemek kapalı telemetri şemasını bozar ve
koşu sayaçlarını her sensörde tekrarlar. Bunları sonradan sensör olaylarından
hesaplamak ise kavşak içi araçları, boş parçaları ve fiilî kalkış anlarını
kaybettirir. İki dosya ek yer kaplar. Karşılığında ölçümler aynı koşu ve
adım etiketiyle eşleştirilebilir. Senkron gönderim yavaş bir sunucuda koşunun
gerçek süresini uzatır, simülasyon zamanını değiştirmez.

## Geçiş ve genişletme

Mevcut sentetik sensör prototipi SUMO kurulmadan çalışmaya devam eder.
TraCI yalnızca SUMO trafik koşusu için gerekir. Backend, ML ve dashboard
için veri göçü veya yeni uç gerekmez. KPI sürümü bağımsız ilerler. İsteğe
bağlı alan eklemek alt sürüm (`1.1.0`), zorunlu alan eklemek, alan silmek
veya tip, birim ya da ölçüm anlamını değiştirmek yeni ana sürüm (`2.0.0`)
gerektirir. Eski koşular kendi sürümleriyle
okunur. İlerideki sinyal kontrolü ve farklı araç sınıfları senaryo ve
sürücü katmanında ele alınır. Yeni dış veri akışları önce ayrı bir
sözleşmeyle tanımlanır.
