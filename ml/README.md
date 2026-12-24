# CityMind ML ve Analitik Modülü (`ml/`)

Bu modül, **CityMind** akıllı şehir platformundaki trafik (`traffic`), hava kalitesi (`air_quality`) ve enerji (`energy`) sensörlerinden gelen canlı veya yığın telemetri akışları üzerinde düşük gecikmeli, sayısal olarak güvenli **anomali tespiti** gerçekleştirir.

Tüm girdi ve çıktı modelleri [contracts/telemetry_schema.json](../contracts/telemetry_schema.json) (`schema_version: "1.0.0"`) kontratındaki `TelemetryEvent` ve `$defs.AnomalyResult` tanımlarıyla birebir uyumludur.

Backend, her yeni telemetri olayını bu dedektöre verir
([ADR-0005](../contracts/adr/0005-inline-anomaly-detection.md)).

### Ölçülen başarım ve sınırlar

`python -m scripts.anomaly_quality` komutu dedektörü bağımsız simülatörün
enjeksiyon etiketleriyle karşılaştırır. 24 Aralık 2026 koşusunda (tohum 11-15,
5.760 olay, %5 enjeksiyon) 292 anomalinin 257'si yakalandı ve 5.468 normal
olayın 29'u (%0,5) yanlış alarm aldı.

Bu sayılar **sentetik veriye** aittir ve ayarlar aynı simülatörde seçilmiştir.
Gerçek sensör başarımını göstermez. SUMO koşuları 180 saniyedir ve sensör
başına örnek azdır.

---

## 1. Algoritma ve Mimari Tasarım

`StreamingAnomalyDetector`, her `(sensor_id, metric_name)` çifti için bağımsız, bellek sınırı garanti altına alınmış bir `collections.deque(maxlen=window_size)` kayan penceresi yönetir.

### 1.1 Sızıntısız (Causal) Akış Değerlendirmesi
Yeni bir gözlem $x_t$ geldiğinde taban istatistikleri yalnızca geçmiş pencere $W_{t-1}$ üzerinden hesaplanır; $x_t$ değerlendirme tamamlanmadan pencereye dahil edilmez.

### 1.2 Soğuk Başlangıç (Warm-up) Koruması
Penceredeki örnek sayısı `min_samples` değerinden azken gözlem pencereye
eklenir ve alarm üretilmez (`is_anomaly=False`, `baseline_mean=None`).

### 1.3 Eğilimden Sapma Skoru
Son `window_size` normal gözleme doğru uydurulur. Beklenen değer doğrunun
sıradaki adımdaki değeridir ([ADR-0006](../contracts/adr/0006-trend-aware-anomaly-score.md)).

$$\text{skor} = \frac{|x_t - \hat{x}_t|}{\max(1.4826 \cdot \text{MAD(artıklar)},\; 0.05 \cdot |\text{medyan}|,\; 10^{-3})}$$

Skor `threshold` (8) ve üzerindeyse gözlem anomalidir.

### 1.4 Pencere Koruması ve Düzey Değişimi
Anomaliler pencereye eklenmez. Art arda `reset_after` (5) alarm gelirse
serinin yeni bir düzeye geçtiği kabul edilir ve pencere bu değerlerle yeniden
kurulur.

### 1.5 Sayısal Güvenlik
`None`, `NaN`, `Inf`, `-Inf`, `bool` veya sayısal olmayan (`str`, `dict`, `list`) metrik değerleri çıkarımı çökertmez; taban penceresine eklenmeden `is_anomaly=False`, `severity="none"` ve açıklayıcı Türkçe `reason` ile güvenli biçimde raporlanır.

---

## 2. Yapılandırma Parametreleri (`DetectorConfig`)

| Parametre | Tip | Varsayılan | Kısıt | Açıklama |
| :--- | :--- | :--- | :--- | :--- |
| `window_size` | `int` | `12` | `3 .. 1000` | Eğilimin uydurulduğu son normal gözlem sayısı |
| `min_samples` | `int` | `8` | `3 <= min_samples <= window_size` | Soğuk başlangıçtan çıkmak için gereken gözlem sayısı |
| `threshold` | `float` | `8.0` | `> 0.0` | Anomali karar eşiği |
| `relative_floor` | `float` | `0.05` | `> 0.0` | Ölçeğin pencere medyanına oranla alt sınırı |
| `reset_after` | `int` | `5` | `>= 2` | Yeni düzey sayılan art arda alarm sayısı |
| `max_series` | `int` | `10000` | `>= 1` | Tutulan en fazla seri; aşılınca en uzun süredir güncellenmeyen silinir |
| `severity_thresholds` | `dict[str, float]` | `{"low": 8, "medium": 12, "high": 16, "critical": 24}` | `0 < low <= medium <= high <= critical` | Skoru önem seviyesine eşleyen alt sınırlar |

### Önem Seviyesi (`Severity`) Eşlemesi
- `is_anomaly == False` ise her zaman `"none"` döner.
- `is_anomaly == True` ise skor `severity_thresholds` sınırlarına göre `"low"`, `"medium"`, `"high"` veya `"critical"` olur.

---

## 3. Kullanım Örnekleri

### 3.1 Tekil ve Yığın Telemetri Değerlendirmesi

```python
from ml import DetectorConfig, StreamingAnomalyDetector

config = DetectorConfig(window_size=12, min_samples=8, threshold=8.0)
detector = StreamingAnomalyDetector(config=config)

# Normal gözlemlerle pencereyi ısıtma
for i in range(12):
    detector.evaluate_event(
        {
            "schema_version": "1.0.0",
            "event_id": f"00000000-0000-4000-8000-{i:012d}",
            "sensor_id": "air-muhendislik-03",
            "zone_id": "zone-muhendislik",
            "sensor_type": "air_quality",
            "timestamp": "2026-12-20T09:00:00Z",
            "location": {"lat": 38.6763, "lon": 39.1918},
            "metrics": {"pm25_ug_m3": 24.0 + (i % 3) * 0.5, "co2_ppm": 420.0, "aqi": 68},
            "is_injected_anomaly": False,
        }
    )

# Ani PM2.5 sıçramasını değerlendirme
results = detector.evaluate_event(
    {
        "schema_version": "1.0.0",
        "event_id": "22222222-2222-4222-8222-222222222222",
        "sensor_id": "air-muhendislik-03",
        "zone_id": "zone-muhendislik",
        "sensor_type": "air_quality",
        "timestamp": "2026-12-20T09:05:00Z",
        "location": {"lat": 38.6763, "lon": 39.1918},
        "metrics": {"pm25_ug_m3": 145.0, "co2_ppm": 421.0, "aqi": 210},
        "is_injected_anomaly": True,
    }
)

for r in results:
    if r.is_anomaly:
        print(r.metric_name, r.severity, r.score, r.reason)

# Yığın değerlendirme ve durum sıfırlama
batch_results = detector.evaluate_batch([])
detector.reset()
```

### 3.2 Demo Çalıştırma

Proje kök dizininden aşağıdaki komutla örnek trafik, hava kalitesi ve enerji anomali tespiti demosu çalıştırılabilir:

```powershell
python -m ml.demo
```
