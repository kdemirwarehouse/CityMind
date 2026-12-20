# ADR-0001: Çekirdek Telemetri Zarfı ve REST API Kontratları

- **Durum:** Kabul Edildi
- **Tarih:** 2026-12-20
- **Sorumlu:** `citymind-architect`
- **Kapsam:** `contracts/`, `simulator/`, `backend/`, `ml/`, `dashboard/`

## 1. Bağlam

CityMind platformunda sanal şehir sensör simülatörü (`simulator/`), gerçek zamanlı API/depolama katmanı (`backend/`), anomali tespiti ve tahminleme modülü (`ml/`) ile web arayüzü (`dashboard/`) paralel olarak geliştirilecektir. Paralel Kademe 2 geliştirmenin çakışmasız yürüyebilmesi için tekil, makine tarafından doğrulanabilir ve sürümlenmiş veri/API kontratlarına ihtiyaç vardır.

## 2. Alınan Kararlar

1. **JSON Schema Draft 2020-12 Tek Kaynağı (`contracts/telemetry_schema.json`):**
   - Kök şema doğrudan ortak telemetri olay zarfını (`TelemetryEvent`) doğrular.
   - `sensor_type` alanına bağlı `allOf` + `if/then` kurallarıyla `traffic`, `air_quality` ve `energy` metrikleri kesin sınır ve birimlerle ayrıştırılır.
   - `AnomalyResult`, API istek/yanıt zarfları ve `ErrorResponse` aynı dosyanın `$defs` bölümünde tutulur; REST uçları `x-api-endpoints` altında tanımlanır.
2. **Faz-1 Senkron REST + Idempotency Modeli:**
   - Dış mesaj broker'ı (Kafka/RabbitMQ) olmadan hızlı uçtan uca entegrasyon için `POST /api/v1/telemetry`, `POST /api/v1/telemetry/batch`, `POST /api/v1/anomalies` ve `GET` uçları benimsendi.
   - Telemetri için `event_id`, anomali için `(event_id, metric_name)` idempotency anahtarı olarak zorunlu kılındı.
3. **Sınırlı Geri Basınç (Bounded Backpressure):**
   - Batch üst sınırı `500` olay, liste sorgu `limit` üst sınırı `1000` olarak sabitlendi; aşırı yük durumunda `429` + `Retry-After` döndürülmesi kararlaştırıldı.

## 3. Değerlendirilen Alternatifler ve Ödünleşimler

| Karar Alanı | Seçilen Yaklaşım | Elenen Alternatif | Ödünleşim ve Gerekçe |
| :--- | :--- | :--- | :--- |
| **Şema Formatı** | JSON Schema Draft 2020-12 + `x-api-endpoints` | Protobuf / Avro + ayrı OpenAPI YAML | Python `pydantic` ve `jsonschema` ile ek derleme adımı olmadan doğrudan doğrulanır; yüksek hacimde ikili serileştirmeye geçilirse `v2.0.0` ile evrilebilir. |
| **Zaman Damgası** | Sıkı ISO-8601 UTC (`Z` veya `+00:00`) | Unix epoch veya yerel saat dilimi | İnsan okunabilirliği, Python/JS uyumu ve zaman dilimi kayması hatalarını sıfırlaması nedeniyle ISO-8601 UTC seçildi. |
| **Anomali Kimliği** | Bileşik `(event_id, metric_name)` | Yalnızca `event_id` | Tek bir telemetri olayında birden fazla metrik (örn. `pm25_ug_m3` ve `aqi`) eşzamanlı anomali üretebileceğinden bileşik anahtar seçildi. |
| **Soğuk Başlangıç** | `baseline_mean: number \| null` | Varsayılan `0.0` değeri | Gerçek ortalama `0.0` ile veri yokluğunu karıştırmamak için açık `null` desteği eklendi. |

## 4. Sürümleme ve Göç Kuralları

- **PATCH (`1.0.x`):** Açıklama veya dokümantasyon düzeltmeleri; şema doğrulama davranışını değiştirmez.
- **MINOR (`1.x.0`):** İsteğe bağlı yeni alanlar veya yeni bir `sensor_type` / WebSocket streaming zarfı eklenmesi; mevcut `1.0.0` üreticileri kırılmaz.
- **MAJOR (`2.0.0`):** Zorunlu alan ekleme, tip/birim değiştirme veya alan silme; `/api/v2/` yol öneki altında paralel yayın gerektirir.
