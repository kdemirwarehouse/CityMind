# SUMO adaptörü v1.0.0

Bu süreç içi Python arayüzü gelecekteki SUMO sürücüsü ile CityMind
simülatörü arasındadır. Ağ dosyası sürücü kurulurken seçilir. TraCI
bağlantısı ve veri gönderimi bu sözleşmenin dışındadır.

```python
class SumoAdapter(Protocol):
    def start(self, config: SumoRunConfig) -> None: ...
    def step(self) -> tuple[TrafficSample, ...]: ...
    def close(self) -> None: ...
```

## Koşu ve ölçüm

| Nesne | Alan | Python tipi | Anlam ve örnek |
| --- | --- | --- | --- |
| `SumoRunConfig` | `seed` | `int` | Sabit rastgelelik tohumu, ör. `42` |
| | `start_utc` | `str` | ISO 8601 UTC başlangıcı, ör. `2026-12-20T09:00:00Z` |
| | `step_seconds` | `int` | Pozitif adım süresi, ör. `1` s |
| | `duration_seconds` | `int` | Adımın pozitif tam katı, ör. `3600` s |
| `TrafficSample` | `edge_id` | `str` | SUMO yönlü yol parçasının kimliği, ör. `edge_A` |
| | `vehicle_count` | `int` | Son adımda parçada gözlenen araç adedi, ör. `4` |
| | `avg_speed_mps` | `float \| None` | Bu araçların ortalama hızı, ör. `8.5` m/s. Araç yoksa `None` |

`start` bir koşu açar. Her `step` tam bir adım ilerler ve izlenen parçaları
`edge_id` sırasıyla birer kez döndürür. Çağıran, sonuçları işlemeden yeni
adım istemez. Sıfır tabanlı `i` adımının zaman etiketi, aralığın başlangıcı
olan `start_utc + i × step_seconds` değeridir. Örnekte ilk iki etiket
`09:00:00Z` ve `09:00:01Z` olur. Süre dolduktan sonra `step`, `StopIteration`
yükseltir. Geçersiz ayarlar `ValueError`, geçersiz çağrı sırası veya motor
hatası `RuntimeError` üretir. Başarısız adım otomatik yinelenmez. Çağıran
`finally` içinde `close` çağırır. Tekrarlanan kapatma güvenlidir.

## Telemetriye geçiş

Koordinatör aynı tohumu ve açık zaman etiketini mevcut simülatöre verir.
Gelecekteki eşleme katmanı parça kimliğini sensöre, bölgeye ve WGS84 konumuna
bağlar. Geçerli hızı 3,6 ile çarparak km/saate dönüştürür. Hız yoksa veya
yoğunluk indeksi hesaplanamıyorsa sahte sıfır üretmeden trafik olayını atlar.
Yalnızca [telemetri v1](telemetry_schema.json) ile doğrulanan tam olaylar
gönderilir. Aynı adım ve sensörün yeniden tesliminde aynı `event_id` kullanılır.
İmza veya birim değişikliği yeni ana sürüm gerektirir.
