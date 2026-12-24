# CityMind Veri ve API Kontratları (`contracts/`)

Bu dizin, **CityMind** akıllı şehir platformundaki paralel geliştirilen bileşenlerin (`simulator/`, `backend/`, `ml/` ve `dashboard/`) %100 uyumlu çalışması için **tek doğruluk kaynağıdır (single source of truth)**.

- Ana şema dosyası: [telemetry_schema.json](telemetry_schema.json) (`JSON Schema Draft 2020-12`)
- Mimari karar kaydı: [0001-telemetry-and-api-contracts.md](adr/0001-telemetry-and-api-contracts.md)

---

## 1. Sürümleme ve Zaman Damgası Kuralları

- **`schema_version`**: `"1.0.0"` (SemVer). Geriye dönük uyumlu isteğe bağlı alan eklemeleri MINOR (`1.1.0`), zorunlu alan veya tip/anlam kıran değişiklikler MAJOR (`2.0.0`) sürüm gerektirir.
- **Zaman damgaları (`timestamp`, `detected_at`, `received_at`, `stored_at`, `generated_at`)**: Kesinlikle **ISO-8601 UTC** biçiminde olmalıdır (`Z` veya `+00:00` son eki zorunludur; naive veya `+03:00` gibi yerel saat farkları reddedilir).
- **Tanımlayıcılar (`event_id`)**: Standart UUID v4 (8-4-4-4-12 hex) biçiminde olmalıdır.

---

## 2. Ortak Telemetri Zarfı (`TelemetryEvent`)

`contracts/telemetry_schema.json` kök şeması doğrudan bir telemetri olayını doğrular:

| Alan | Tip | Zorunlu | Kısıt / Format | Açıklama |
| :--- | :--- | :--- | :--- | :--- |
| `schema_version` | `string` | Evet | Sabit `"1.0.0"` | Kontrat sürümü |
| `event_id` | `string` | Evet | UUID | Olay kimliği ve ingest idempotency anahtarı |
| `sensor_id` | `string` | Evet | `1..128` karakter, `[A-Za-z0-9._:-]+` | Sensör tekil kimliği |
| `zone_id` | `string` | Evet | `1..64` karakter, `[A-Za-z0-9._:-]+` | Şehir bölge kimliği |
| `sensor_type` | `string` | Evet | `"traffic" \| "air_quality" \| "energy"` | Metrik şeması seçici (discriminator) |
| `timestamp` | `string` | Evet | ISO-8601 UTC (`Z` veya `+00:00`) | Ölçümün üretim zamanı |
| `location` | `object` | Evet | `{"lat": -90..90, "lon": -180..180}` | WGS-84 coğrafi konum (derece) |
| `metrics` | `object` | Evet | `sensor_type`'a bağlı alt şema | Alana özgü sensör ölçümleri |
| `is_injected_anomaly` | `boolean` | Hayır | Varsayılan `false` | Simülatör sentetik anomali yer gerçeği etiketi |

> **Not:** Üreticiler (`simulator/`) her olayda `schema_version: "1.0.0"` ve `is_injected_anomaly` alanlarını açıkça göndermelidir. HTTP alım katmanı (`backend/`), ad-hoc istemciler `is_injected_anomaly` alanını atlarsa varsayılan `false` değerini uygular.

---

## 3. Sensör Metrik Şemaları ve Birimleri

`metrics` nesnesi yalnızca ilgili `sensor_type` alanlarına izin verir (`additionalProperties: false`).

### 3.1 `traffic` (`$defs.TrafficMetrics`)

| Alan | Tip | Birim | Geçerli Aralık | Açıklama |
| :--- | :--- | :--- | :--- | :--- |
| `congestion_index` | `number` (`float`) | `%` (indeks) | `0.0 .. 100.0` | Yol yoğunluk oranı |
| `avg_speed_kmh` | `number` (`float`) | `km/h` | `>= 0.0` | Ortalama araç hızı |
| `vehicle_count` | `integer` | `adet` | `>= 0` | Ölçüm aralığındaki araç sayısı |

### 3.2 `air_quality` (`$defs.AirQualityMetrics`)

| Alan | Tip | Birim | Geçerli Aralık | Açıklama |
| :--- | :--- | :--- | :--- | :--- |
| `pm25_ug_m3` | `number` (`float`) | `µg/m³` | `>= 0.0` | PM2.5 partikül madde yoğunluğu |
| `co2_ppm` | `number` (`float`) | `ppm` | `>= 0.0` | Karbondioksit konsantrasyonu |
| `aqi` | `integer` | `AQI` (indeks) | `0 .. 500` | Hava Kalitesi İndeksi |

### 3.3 `energy` (`$defs.EnergyMetrics`)

| Alan | Tip | Birim | Geçerli Aralık | Açıklama |
| :--- | :--- | :--- | :--- | :--- |
| `load_kw` | `number` (`float`) | `kW` | `>= 0.0` | Anlık elektrik yükü |
| `voltage_v` | `number` (`float`) | `V` (Volt) | `> 0.0` (kesin pozitif) | Hat gerilimi |
| `renewable_ratio` | `number` (`float`) | oran | `0.0 .. 1.0` | Yenilenebilir kaynak payı |

---

## 4. Anomali Sonucu Şeması (`$defs.AnomalyResult`)

ML modülü (`ml/`) tarafından üretilen ve `POST /api/v1/anomalies` üzerinden `backend/` katmanına aktarılan standart çıktı nesnesidir:

| Alan | Tip | Zorunlu | Açıklama |
| :--- | :--- | :--- | :--- |
| `event_id` | `string` (UUID) | Evet | İncelenen telemetri olayının `event_id` değeri |
| `sensor_id` | `string` | Evet | Sensör kimliği |
| `zone_id` | `string` | Evet | Bölge kimliği |
| `sensor_type` | `string` | Evet | `"traffic" \| "air_quality" \| "energy"` |
| `metric_name` | `string` | Evet | Tetikleyici metrik adı (örn. `pm25_ug_m3`, `load_kw` veya çok değişkenli modeller için `multivariate`) |
| `value` | `number` | Evet | Gözlenen metrik değeri |
| `baseline_mean` | `number \| null` | Evet | Beklenen taban değer (soğuk başlangıçta `null`, bkz. [ADR-0006](adr/0006-trend-aware-anomaly-score.md)) |
| `score` | `number` (`float`) | Evet | Model anomali skoru (örn. mutlak Z-skoru veya `[0.0, 1.0]` normalize skor) |
| `is_anomaly` | `boolean` | Evet | Anomali sınıflandırma bayrağı |
| `severity` | `string` | Evet | `"none" \| "low" \| "medium" \| "high" \| "critical"` |
| `reason` | `string` | Evet | Kısa, açıklayıcı gerekçe metni |
| `detected_at` | `string` | Evet | Tespit zamanı (ISO-8601 UTC) |

**Tutarlılık Kuralı:** `is_anomaly == false` ise `severity` mutlaka `"none"` olmalıdır. `is_anomaly == true` ise `severity` değeri `"low" | "medium" | "high" | "critical"` değerlerinden biri olmalıdır.

---

## 5. Örnek JSON Yükleri

### 5.1 Trafik (`traffic`)

```json
{
  "schema_version": "1.0.0",
  "event_id": "11111111-1111-4111-8111-111111111111",
  "sensor_id": "traffic-rektorluk-01",
  "zone_id": "zone-rektorluk",
  "sensor_type": "traffic",
  "timestamp": "2026-12-20T09:00:00Z",
  "location": {
    "lat": 38.6783,
    "lon": 39.2029
  },
  "metrics": {
    "congestion_index": 74.5,
    "avg_speed_kmh": 22.4,
    "vehicle_count": 142
  },
  "is_injected_anomaly": false
}
```

### 5.2 Hava Kalitesi (`air_quality`)

```json
{
  "schema_version": "1.0.0",
  "event_id": "22222222-2222-4222-8222-222222222222",
  "sensor_id": "air-muhendislik-03",
  "zone_id": "zone-muhendislik",
  "sensor_type": "air_quality",
  "timestamp": "2026-12-20T09:00:05.123456+00:00",
  "location": {
    "lat": 38.6763,
    "lon": 39.1918
  },
  "metrics": {
    "pm25_ug_m3": 38.2,
    "co2_ppm": 445.0,
    "aqi": 108
  },
  "is_injected_anomaly": false
}
```

### 5.3 Enerji (`energy`)

```json
{
  "schema_version": "1.0.0",
  "event_id": "33333333-3333-4333-8333-333333333333",
  "sensor_id": "energy-hastane-07",
  "zone_id": "zone-hastane",
  "sensor_type": "energy",
  "timestamp": "2026-12-20T09:00:10Z",
  "location": {
    "lat": 38.6786,
    "lon": 39.2072
  },
  "metrics": {
    "load_kw": 1890.4,
    "voltage_v": 231.4,
    "renewable_ratio": 0.28
  },
  "is_injected_anomaly": true
}
```

### 5.4 Anomali Sonucu (`$defs.AnomalyResult`)

```json
{
  "event_id": "33333333-3333-4333-8333-333333333333",
  "sensor_id": "energy-hastane-07",
  "zone_id": "zone-hastane",
  "sensor_type": "energy",
  "metric_name": "load_kw",
  "value": 1890.4,
  "baseline_mean": 1120.0,
  "score": 4.35,
  "is_anomaly": true,
  "severity": "high",
  "reason": "Enerji yuku kayan pencere ortalamasinin 4.35 standart sapma uzerine cikti.",
  "detected_at": "2026-12-20T09:00:11Z"
}
```

---

## 6. REST API Kontrat Özeti (`x-api-endpoints`)

| Metod ve Yol | Rol / Akış | Sorgu Parametreleri | İstek Gövdesi | Başarılı Yanıt ve Şema |
| :--- | :--- | :--- | :--- | :--- |
| `GET /health` | Tüm modüller → `backend` | — | — | `200` (`$defs.HealthResponse`) |
| `POST /api/v1/telemetry` | `simulator` → `backend` | — | `#` (`TelemetryEvent`) | `201` (yeni) / `200` (tekrar) (`$defs.TelemetryIngestResponse`) |
| `POST /api/v1/telemetry/batch` | `simulator` → `backend` | — | `$defs.TelemetryBatchRequest` (`1..500`) | `200` (`$defs.TelemetryBatchResponse`) |
| `GET /api/v1/telemetry/latest` | `ml`, `dashboard` ← `backend` | `zone_id`, `sensor_type`, `limit` (`1..1000`, varsayılan `100`) | — | `200` (`$defs.TelemetryListResponse`) |
| `GET /api/v1/dashboard/summary` | `dashboard` ← `backend` | — | — | `200` (`$defs.DashboardSummaryResponse`) |
| `GET /api/v1/anomalies` | `dashboard`, `ml` ← `backend` | `zone_id`, `sensor_type`, `severity`, `limit` (`1..1000`, varsayılan `100`) | — | `200` (`$defs.AnomalyListResponse`) |
| `POST /api/v1/anomalies` | `ml` → `backend` | — | `$defs.AnomalyResult` | `201` (yeni) / `200` (tekrar) (`$defs.AnomalyIngestResponse`) |

### Standart Hata Zarfı (`$defs.ErrorResponse`)

Tüm `4xx`/`5xx` yanıtları istemciye ham stack trace sızdırmadan aşağıdaki zarfı kullanmalıdır:
- `413` (`PAYLOAD_TOO_LARGE`): Batch boyutu (`> 500`) veya HTTP gövde sınırı aşıldığında.
- `422` (`VALIDATION_ERROR`): Şema, enum, aralık veya UTC zaman damgası doğrulaması başarısız olduğunda.
- `429` (`RATE_LIMIT_EXCEEDED`): Geri basınç/tampon sınırı aşıldığında (`Retry-After` başlığı ile).
- `503` (`SERVICE_UNAVAILABLE`): Depolama veya çekirdek bağımlılık hazır olmadığında.

---

## 7. Güvenilirlik, Geri Basınç, Güvenlik ve Sahiplik Sınırları

1. **Idempotency ve Yeniden Deneme:**
   - Telemetri alımı `event_id` anahtarı ile, anomali alımı `(event_id, metric_name)` bileşik anahtarı ile tekilleştirilir.
   - İstemciler (`simulator/`, `ml/`) ağ hataları, `429` ve `503` yanıtları için jitter eklenmiş üstel geri çekilme (exponential backoff) kullanmalı; `422` şema hatalarını yeniden denememelidir.
2. **Geri Basınç (Backpressure):**
   - `POST /api/v1/telemetry/batch` en fazla **500** olay kabul eder; `GET` liste uçları `limit` değerini **1000** ile sınırlar.
   - Backend bellek içi tampon veya yazma kuyruğu doyduğunda sessizce veri düşürmek veya OOM'a gitmek yerine HTTP `429` + `Retry-After` döndürür.
3. **Güvenlik Sınırları:**
   - Tüm dış girdiler Pydantic/JSON Schema ile sınırda doğrulanır; `additionalProperties: false` sayesinde beklenmeyen alanlar engellenir.
   - Kod içine parola/anahtar gömülmez; hata yanıtlarında stack trace veya iç dosya yolları yer almaz.
4. **Modül Sahiplik Sınırları:**
   - `simulator/`: Yalnızca geçerli telemetri üretir ve `POST /api/v1/telemetry(/batch)` uçlarına gönderir.
   - `backend/`: Şema doğrulama, idempotent depolama, sorgu/özet API'leri ve geri basınç yönetimini üstlenir.
   - `ml/`: `$defs.AnomalyResult` üretir. Backend, yeni telemetriyi dedektöre süreç içinde verir ([ADR-0005](adr/0005-inline-anomaly-detection.md)). Harici bir analiz süreci `POST /api/v1/anomalies` ile de bildirebilir.
   - `dashboard/`: Yalnızca `GET` özet ve liste uçlarını tüketir; yeni backend alanı varsaymaz.
