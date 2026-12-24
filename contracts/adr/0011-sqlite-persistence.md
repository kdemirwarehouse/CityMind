# ADR-0011: Telemetri ve anomaliler için SQLite kalıcılığı

Durum: Kabul edildi (2026-12-25)

## Bağlam

Backend yalnızca bellekte tutuyordu; yeniden başlatınca veri siliniyordu.

## Karar

- `CITYMIND_DB_PATH` verilirse olaylar ve anomaliler o SQLite dosyasına yazılır.
  Verilmezse davranış eskisi gibidir (yalnızca bellek).
- Bellek tamponu okuma katmanı olarak kalır; API yanıtları değişmez. Açılışta
  dosyadaki son `CITYMIND_MAX_TELEMETRY_BUFFER` olay ve son
  `CITYMIND_MAX_ANOMALY_BUFFER` anomali belleğe yüklenir.
- Tekillik dosyada da zorlanır: telemetri için `event_id`, anomali için
  `(event_id, metric_name)` birincil anahtardır.
- Bir toplu istek tek işlemde yazılır. Yazma başarısızsa bellek değişmez ve
  istek hata alır; istemci aynı kimliklerle yeniden deneyebilir.
- Yüklenen olaylar dedektörden sessizce geçirilir; pencereler yeniden kurulur,
  eski olaylar için yeni anomali üretilmez.
- Yalnızca standart kütüphanedeki `sqlite3` kullanılır.

## Sonuçlar

- Kalıcılık açıkken bellekten düşmüş bir olayın tekrar gönderimi de reddedilir
  (yalnız bellek kipinde yeniden kabul edilirdi).
- Dosya kendiliğinden küçülmez; silmek için backend kapalıyken dosya kaldırılır.
- Olay yazıldıktan sonra, anomalisi yazılmadan süreç kapanırsa o anomali
  kaybolur.
- Aynı dosyayı tek backend süreci kullanmalıdır.
