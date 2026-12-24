# CityMind ML ve Analitik Modülü (`ml/`)

Bu modül, **CityMind** akıllı şehir platformundaki trafik (`traffic`), hava kalitesi (`air_quality`) ve enerji (`energy`) sensörlerinden gelen canlı veya yığın telemetri akışları üzerinde düşük gecikmeli, sayısal olarak güvenli **anomali tespiti** gerçekleştirir.

Tüm girdi ve çıktı modelleri [contracts/telemetry_schema.json](../contracts/telemetry_schema.json) (`schema_version: "1.0.0"`) kontratındaki `TelemetryEvent` ve `$defs.AnomalyResult` tanımlarıyla birebir uyumludur.

Backend, her yeni telemetri olayını bu dedektöre verir
([ADR-0005](../contracts/adr/0005-inline-anomaly-detection.md)).

### Bilinen sınırlama

Dedektör günlük döngüyü bilmez. Bağımsız simülatörde her adım 15 sanal
dakikadır ve değerler gün içinde sürekli kayar. Anomali eklenmemiş veride de
çok sayıda yanlış alarm üretir. Güncel sayılar için depo kökünde
`python -m scripts.anomaly_quality` çalıştırın. SUMO koşuları 180 saniyedir ve
sensör başına örnek azdır. Dört talep profilinin telemetrisi denendiğinde hiç
anomali üretilmedi.

---

## 1. Algoritma ve Mimari Tasarım

`StreamingAnomalyDetector`, her `(sensor_id, metric_name)` çifti için bağımsız, bellek sınırı garanti altına alınmış bir `collections.deque(maxlen=window_size)` kayan penceresi yönetir.

### 1.1 Sızıntısız (Causal) Akış Değerlendirmesi
Yeni bir gözlem $x_t$ geldiğinde taban istatistikleri yalnızca geçmiş pencere $W_{t-1}$ üzerinden hesaplanır; $x_t$ değerlendirme tamamlanmadan pencereye dahil edilmez.

### 1.2 Soğuk Başlangıç (Warm-up) Koruması
- Penceredeki örnek sayısı `len(window) < min_samples` iken dedektör **soğuk başlangıç** modundadır.
- Gözlem pencereye eklenir ancak yanlış alarm üretilmez (`is_anomaly=False`, `severity="none"`, `baseline_mean=None`, `score=0.0`).

### 1.3 Hibrit Kayan Z-Score + MAD Skorlama
Yeterli örnek toplandığında (`len(window) >= min_samples`) hem parametrik hem de dayanıklı (robust) ölçek istatistikleri hesaplanır:

1. **Kayan Z-Skoru:**
   $$z = \frac{|x_t - \mu|}{\sigma}$$
2. **Düzeltilmiş MAD Skoru (Median Absolute Deviation):**
   $$\text{MAD} = \text{median}(|W_{t-1} - m|), \quad \hat{\sigma}_{\text{robust}} = 1.4826 \cdot \text{MAD}, \quad z_{\text{MAD}} = \frac{|x_t - m|}{\hat{\sigma}_{\text{robust}}}$$
   - **Sıfır Varyans Fallback:** Sabit sensör serilerinde ($\sigma \approx 0$) sıfıra bölme hatası oluşmaz; medyan tabanlı ölçek alt sınırı ($\max(0.02 \cdot |m|, 10^{-3})$) üzerinden dayanıklı sapma hesaplanır.
   - **Aykırı Değer Baskınlığı (Outlier Contamination):** Pencerede soğuk başlangıçtan kalan uç değerler nedeniyle pencere içinde medyandan aşırı sapan örnek bulunduğunda ve $\sigma > 2.0 \cdot \hat{\sigma}_{\text{robust}}$ oluştuğunda standart sapma şişmesini maskelememek için MAD skoru devreye girer.

### 1.4 Taban Penceresi Zehirlenme Koruması (Poisoning Prevention)
`is_anomaly=True` olarak sınıflandırılan aşırı aykırı değerler taban penceresine **eklenmez**. Bu sayede:
- Taban ortalaması ($\mu$) ve standart sapması ($\sigma$) bozulmaz.
- Ardışık gelen ikinci ve üçüncü sıçramalar da aynı hassasiyetle yakalanır.

### 1.5 Sayısal Güvenlik
`None`, `NaN`, `Inf`, `-Inf`, `bool` veya sayısal olmayan (`str`, `dict`, `list`) metrik değerleri çıkarımı çökertmez; taban penceresine eklenmeden `is_anomaly=False`, `severity="none"` ve açıklayıcı Türkçe `reason` ile güvenli biçimde raporlanır.

---

## 2. Yapılandırma Parametreleri (`DetectorConfig`)

| Parametre | Tip | Varsayılan | Kısıt | Açıklama |
| :--- | :--- | :--- | :--- | :--- |
| `window_size` | `int` | `30` | `2 .. 100000` | Her `(sensor_id, metric_name)` için kayan pencere kapasitesi |
| `min_samples` | `int` | `10` | `2 <= min_samples <= window_size` | Soğuk başlangıçtan çıkmak için gereken minimum gözlem sayısı |
| `max_series` | `int` | `10000` | `>= 1` | Tutulan en fazla seri sayısı; aşılınca en uzun süredir güncellenmeyen silinir |
| `z_threshold` | `float` | `3.0` | `> 0.0` | Standart kayan Z-skoru anomali eşiği |
| `mad_threshold` | `float` | `3.5` | `> 0.0` | Düzeltilmiş MAD skoru anomali eşiği |
| `severity_thresholds` | `dict[str, float]` | `{"low": 3.0, "medium": 4.0, "high": 5.5, "critical": 7.5}` | `0 < low <= medium <= high <= critical` | Anomali skorunu önem seviyesine eşleyen alt sınırlar |

### Önem Seviyesi (`Severity`) Eşlemesi
- `is_anomaly == False` ise her zaman `"none"` döner.
- `is_anomaly == True` ise skor `severity_thresholds` sınırlarına göre `"low"`, `"medium"`, `"high"` veya `"critical"` seviyelerinden birine eşlenir (kontrat tutarlılık kuralı gereği anomali durumunda asla `"none"` dönmez).

---

## 3. Kullanım Örnekleri

### 3.1 Tekil ve Yığın Telemetri Değerlendirmesi

```python
from ml import DetectorConfig, StreamingAnomalyDetector

config = DetectorConfig(
    window_size=30,
    min_samples=10,
    z_threshold=3.0,
    mad_threshold=3.5,
)
detector = StreamingAnomalyDetector(config=config)

# Normal gözlemlerle pencereyi ısıtma
for i in range(12):
    detector.evaluate_event(
        {
            "schema_version": "1.0.0",
            "event_id": f"00000000-0000-4000-8000-{i:012d}",
            "sensor_id": "air-besiktas-03",
            "zone_id": "zone-besiktas",
            "sensor_type": "air_quality",
            "timestamp": "2026-12-20T09:00:00Z",
            "location": {"lat": 41.0422, "lon": 29.0067},
            "metrics": {"pm25_ug_m3": 24.0 + (i % 3) * 0.5, "co2_ppm": 420.0, "aqi": 68},
            "is_injected_anomaly": False,
        }
    )

# Ani PM2.5 sıçramasını değerlendirme
results = detector.evaluate_event(
    {
        "schema_version": "1.0.0",
        "event_id": "22222222-2222-4222-8222-222222222222",
        "sensor_id": "air-besiktas-03",
        "zone_id": "zone-besiktas",
        "sensor_type": "air_quality",
        "timestamp": "2026-12-20T09:05:00Z",
        "location": {"lat": 41.0422, "lon": 29.0067},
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
