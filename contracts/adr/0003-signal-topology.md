# ADR-0003 — Yaklaşım sinyallerini kavşaklarla eşleştirme

**Kabul edildi · 2026-12-20 · citymind-architect**

## Bağlam

OSM'de trafik ışıkları bir kavşağın giriş kollarına ayrı ayrı işlenebilir.
Bu konumlardaki iki komşulu düğümleri doğrudan kavşak saymak, yaya
geçitlerini de kavşak sayısına katabilir. Yalnızca mesafeye göre birleştirme
ise birbirine yakın bağımsız yolları yanlış eşleştirebilir.

## Karar

- [ADR-0002](0002-geospatial-foundation.md) kapsamındaki **en az üç farklı
  komşu** ölçütü korunur. Kavşak içi bağlantılar ve düğümün kendisi sayılmaz.
  Aynı komşuya giden ve ondan gelen yol parçaları tek komşu oluşturur.
- Genel sinyal tahmini kapalı kalır (`--tls.guess false`). OSM'deki yaklaşım
  sinyalleri, yönlü yol bağlantıları aynı kavşağı gösterdiğinde `netconvert`
  ile o kavşakta birleştirilebilir. Yaya geçidi ışıkları ayrı değerlendirilir.
  Belirsiz eşleşmeler için yeni yol veya sinyal eklenmez.
- Sinyal kontrollü kavşak sayımı için düğümün komşu ölçütünü karşılaması
  ve en az bir araç hareketinin geçerli bir sinyal planına bağlı olması
  gerekir. Bağlantının `tl` değeri bir `tlLogic` kimliğine karşılık gelmeli,
  `linkIndex` değeri ilgili fazların `state` dizilerinde yer almalıdır.
- Servis yolları otomobil ağına alınırken OSM erişim kısıtları korunur.
  Geometri ve dönüş uyarıları görünür kalır.

## Sonuç ve geçiş

Birleştirme düğüm kimliklerini ve sayıları değiştirebilir. Karşılaştırma
için aynı OSM kesiti ve kaydedilmiş dönüşüm seçenekleri kullanılır.
OSM sinyal kayıtları, modelin kavşak eşleştirmeleri ve SUMO'nun ürettiği
fazlar ayrı raporlanır. Sahadaki denetleyici sayısı ve süreler bağımsız
doğrulama gerektirir. [Adaptör v1](../sumo-adapter-v1.md) değişmez.
