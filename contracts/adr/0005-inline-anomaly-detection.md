# ADR-0005 — Anomali tespitini alım akışında çalıştırma

**Kabul edildi · 2026-12-24**

## Bağlam

[ML modülü](../../ml/README.md) hazırdı ancak gelen telemetriyi kimse ona
vermiyordu. `GET /api/v1/anomalies` yalnızca dışarıdan `POST` edilen
kayıtları gösteriyordu.

## Karar

1. Backend, tekil ve toplu alımda **depoya yeni eklenen** her olayı aynı istek
   içinde `StreamingAnomalyDetector`'dan geçirir. Yanıt döndüğünde sonuç
   `GET /api/v1/anomalies` ile okunabilir.
2. Aynı `event_id` yeniden gelirse olay depoya eklenmez ve değerlendirilmez.
   Kayan pencereler değişmez. Bu güvence, telemetri idempotency'si gibi,
   olay halka tamponda durduğu sürece (varsayılan 10.000 olay) ve süreç
   yeniden başlatılmadıkça geçerlidir.
3. Yalnızca `is_anomaly: true` sonuçlar saklanır. `POST /api/v1/anomalies`
   ve kayıt şeması değişmez.
4. Değerlendirme tek kilit altında, olayların geliş sırasıyla yapılır.
   Pencereler sırayla dolduğu için aynı sıradaki aynı veri aynı sonucu verir.
5. Dedektör en fazla 10.000 `(sensor_id, metric_name)` serisi tutar. Sınır
   aşılınca en uzun süredir güncellenmeyen seri silinir.
6. Dedektör hata verirse olay yine saklanır. Hata sunucu günlüğüne yazılır.

## Alternatifler

Ayrı bir ML sürecinin `telemetry/latest` ucunu yoklaması modülleri ayrık
tutardı. Ancak uç en fazla 1000 olay döndürür, yoğun akışta olay kaçar ve
tekrar denetimi ikinci bir yerde tutulur. Mesaj kuyruğu bu prototip için
gereğinden büyüktür.

## Sonuçlar

Alım süresi değerlendirme kadar uzar. Backend artık `ml/` paketine bağlıdır.
Telemetri v1 şeması ve [ADR-0001](0001-telemetry-and-api-contracts.md)
uçları değişmez.
