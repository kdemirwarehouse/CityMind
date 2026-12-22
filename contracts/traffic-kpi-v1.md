# SUMO trafik göstergeleri v1.0.0

Simülatör tek koşunun ölçümlerini UTF-8 `kpi.jsonl` dosyasına zaman sırasıyla
yazar. Her satır bir JSON nesnesidir. Bütün alanlar zorunludur. Sayısal
değerler sonlu olmalı ve negatif olmamalıdır. Bu dosya yerel analiz içindir.
[Telemetri v1](telemetry_schema.json) uçlarına yalnızca `telemetry.jsonl`
içindeki sensör olayları gönderilebilir.

## Örnekleme ve zaman

Örnekleme aralığı N saniye, [adaptör adımının](sumo-adapter-v1.md) pozitif
tam katıdır ve koşu süresini aşamaz. Her N saniyenin sonunda o adımın anlık
değerleri ve koşu başından beri biriken sayaçlar yazılır. Kalkış ve varışlar
örnekler arasındaki adımlarda da izlenir. Son adım her durumda bir kez
kaydedilir. Örneğin N = 10 s ve süre 23 s ise örnekler 10, 20 ve 23. saniye
sonunda alınır.

| Alan | JSON tipi | Anlamı ve birimi |
| --- | --- | --- |
| `schema_version` | string | KPI sözleşmesinin bağımsız sürümü, `"1.0.0"` |
| `scenario_id` | string | JSON senaryosunun boş olmayan kimliği |
| `timestamp` | string | Ölçülen adımın başlangıcı, ISO 8601 UTC (`Z` veya `+00:00`). Aynı adımın telemetri etiketiyle aynıdır. |
| `elapsed_seconds` | integer | Adım sonunda koşu başlangıcından beri geçen süre (s), ilk örnekte N, son örnekte `duration_seconds` |
| `active_vehicles` | integer | Kavşak içi bağlantılar dahil ağdaki aktif araç sayısı |
| `avg_speed_mps` | number veya null | Tüm aktif araçların hızlarının aritmetik ortalaması (m/s). Aktif araç yoksa `null`. |
| `queue_vehicles` | integer | Hızı 0,1 m/s altında olan aktif araç sayısı |
| `avg_waiting_seconds` | number veya null | Tüm aktif araçların o andaki kesintisiz bekleme sürelerinin (TraCI `vehicle.getWaitingTime`) aritmetik ortalaması (s). Sıfır süreler dahildir. Aktif araç yoksa `null`. |
| `total_travel_seconds` | number | O ana dek varan her araç için fiilî kalkıştan varışa geçen sürelerin toplamı (s). İlk varışa kadar 0. |
| `arrived_vehicles` | integer | Koşu başından beri varan araç sayısı |
| `unfinished_trips` | integer | Planlanan toplam yolculuk sayısı eksi `arrived_vehicles`. Henüz kalkmayanlar dahildir. Son satır koşu sonunda tamamlanamayan yolculuk sayısını verir. |
| `edges` | array | İzlenen yönlü rota parçaları, boş parçalar dahil, `edge_id` sırasıyla birer kez |

## Yönlü yol parçaları

Her `edges` öğesi bir nesnedir. Kavşak içi bağlantılardaki araçlar nedeniyle
parça sayımlarının toplamı `active_vehicles` değerinden küçük olabilir.

| Alan | JSON tipi | Anlamı ve birimi |
| --- | --- | --- |
| `edge_id` | string | SUMO yönlü yol parçasının kimliği |
| `vehicle_count` | integer | Son adımda parçada gözlenen araç sayısı |
| `density_vehicles_per_km` | number | `1000 × vehicle_count / uzunluk_m` (araç/km). Yönlü parçanın uzunluğu sıfırdan büyük olmalıdır. Şerit sayısı hesaba katılmaz. |
| `avg_speed_mps` | number veya null | Parçadaki araçların ortalama hızı (m/s). Parça boşsa `null`, duran araçlar için 0. |

## Örnek satır

Başlangıç `09:00:00Z`, adım 1 s ve N = 10 s için ilk örnek
`[09:00:09Z, 09:00:10Z)` adımını gösterir.
`timestamp = start_utc + (elapsed_seconds − step_seconds)` kuralı uygulanır.
Beş planlı yolculuğun ikisi 200 m uzunluğundaki `edge_A` üzerinde aktiftir.

```json
{"schema_version":"1.0.0","scenario_id":"firat","timestamp":"2026-12-22T09:00:09Z","elapsed_seconds":10,"active_vehicles":2,"avg_speed_mps":4.0,"queue_vehicles":1,"avg_waiting_seconds":1.5,"total_travel_seconds":0,"arrived_vehicles":0,"unfinished_trips":5,"edges":[{"edge_id":"edge_A","vehicle_count":2,"density_vehicles_per_km":10.0,"avg_speed_mps":4.0},{"edge_id":"edge_B","vehicle_count":0,"density_vehicles_per_km":0.0,"avg_speed_mps":null}]}
```

Bu örnekte `edge_B` için trafik olayı üretilmez. Sensör eşlemesi, hızdan
sıkışıklık hesabı ve sürüm geçişleri [ADR-0004](adr/0004-traffic-simulation.md)
ile tanımlanır.
