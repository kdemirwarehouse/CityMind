# ADR-0006 — Eğilimi hesaba katan anomali skoru

**Kabul edildi · 2026-12-24**

## Bağlam

[ADR-0005](0005-inline-anomaly-detection.md) ile canlı akışa bağlanan
dedektör değeri kayan pencerenin ortalamasıyla karşılaştırıyordu. Sensör
değerleri gün içinde doğal olarak yükselip alçaldığı için anomali eklenmemiş
sentetik veride olayların yaklaşık dörtte biri alarm aldı. Alarm alan değer
pencereye eklenmediğinden taban eski düzeyde kalıyor ve alarmlar sürüyordu.

## Karar

1. Her `(sensor_id, metric_name)` serisinde son 12 normal gözleme doğru
   uydurulur. Beklenen değer bu doğrunun sıradaki gözlemdeki değeridir.
2. Skor `|değer − beklenen| / ölçek` olur. Ölçek, artıkların medyan mutlak
   sapmasının 1,4826 katıdır ve pencere medyanının %5'inden küçük olamaz.
   Skor 8 ve üzerindeyse anomalidir.
3. Art arda 5 alarm, serinin yeni bir düzeye geçtiği sayılır. Pencere bu beş
   değerle yeniden kurulur.
4. Önem sınırları eşiğe göre ölçeklenir: `low` 8, `medium` 12, `high` 16,
   `critical` 24.
5. `baseline_mean` alanının adı ve tipi değişmez. Artık beklenen değeri taşır.

## Alternatifler ve sınırlar

Yalnızca eşiği yükseltmek ve düz tabanlı pencereyi kısaltmak denendi. İkisi de
eğilimli doğrudan daha fazla yanlış alarm veya daha az yakalama verdi.
Pencere, eşik ve ölçek alt sınırı **bağımsız simülatörün sentetik verisinde**
seçildi (tohum 1 ve 2). Gerçek sensörlerde yeniden ayarlanmaları gerekir.
Küçük ve yavaş sapmalar bu yöntemle yakalanmayabilir.
