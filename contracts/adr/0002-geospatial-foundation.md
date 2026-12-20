# ADR-0002 — Fırat Üniversitesi yol ağı ve SUMO sınırı

**Kabul edildi · 2026-12-20 · citymind-architect**

## Bağlam

Elazığ pilotunda gerçek yol geometrisini, ileride üretilecek araç talebinden
bağımsız doğrulamak istiyoruz. Mevcut sensör simülatörü, API ve ML testleri
SUMO kurulmadan ve internete bağlanmadan da çalışabilmeli.

## Karar

1. `simulator/` pilot alanını WGS84 ondalık dereceyle **batı, güney, doğu,
   kuzey** sırasıyla tanımlar. Pilot sorgusu
   `/api/0.6/map?bbox=39.155,38.663,39.212,38.699` biçimindedir.
   [Kampüs sınırı](https://www.openstreetmap.org/way/438269427) doğuda
   39.2073082° boylamına ulaştığı için sınırı 39.212° seçtik.
   Dönüşümde `--keep-edges.in-geo-boundary` ile aynı dikdörtgen kullanılır.
   Bu seçim yolları sınırda kesmez. Dışarı taşan yol uçları kalabilir.
2. Açıkça indirilen veya yerelden sağlanan OSM XML dosyası çevrimdışı dönüşümün
   girdisidir. Aynı sorgunun içeriği zamanla değişebilir. Tekrar için XML'i,
   kaynak bilgisini, SHA-256 özetini, dönüşüm seçeneklerini ve araç sürümünü
   birlikte saklarız. Beklenen özet uyuşmazsa veya veri alınamazsa işlem durur.
   Ham veri ve üretilen ağ Git dışında kalır. Veri kaynağı
   [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright).
   Türetilen veri tabanı dağıtılırsa atıf ve aynı lisans koşulları korunur.
3. [netconvert](https://sumo.dlr.de/docs/netconvert.html) ile `passenger`
   sınıfına açık bağlantılar seçilir. Sinyal tahmini kapalıdır. OSM yol
   nesneleri, SUMO yönlü yol parçaları ve kavşak içi bağlantılar farklı
   birimlerdir. Bir kavşak adayı, iç bağlantılar hariç en az üç farklı komşusu
   olan düğümdür. OSM `highway=traffic_signals` düğümü, SUMO sinyalli düğümü
   ve sinyal denetleyicisi bire bir eşleşmeyebilir. Sinyal kaydı eksikliği
   sahada ışık bulunmadığını kanıtlamaz.
4. [Adaptör v1](../sumo-adapter-v1.md) simülasyon saatini ve ölçüm birimlerini
   ayırır. Aynı girdiler, yazılım sürümleri, sabit UTC başlangıcı, adım, süre
   ve tohum kullanılır. Gelecekte araç talebi de sabitlenmelidir. Talep
   olmadan yapılan çalıştırma yalnızca ağın yüklenebildiğini sınar.

## Alternatifler ve geçiş

Her koşuda canlı indirme daha az yer kaplardı ancak eski deneyi aynı veriyle
tekrarlamayı zorlaştırırdı. Tüm ulaşım türlerini almak yaya ve bisiklet
analizini mümkün kılardı ancak otomobil ağına ait kavşak ölçüsünü değiştirirdi.
Otobüs ve ring çalışmaları için erişim filtresi yeniden değerlendirilecek.

SUMO çağrılarını doğrudan `TelemetrySimulator` içine eklemek yerine adaptör
sınırını seçtik. Bu seçim ayrıca sensör eşlemesi gerektirir. Mevcut
[ADR-0001](0001-telemetry-and-api-contracts.md) ve telemetri v1 değişmez.
Ölçüm tanımı veya birim değişirse yeni ana sürüm yayımlanır ve farklı
sürümlerin sonuçları doğrudan karşılaştırılmaz.
