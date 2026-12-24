# CityMind Backend Servisi (`backend/`)

Bu modül, **CityMind** akıllı şehir platformunun gerçek zamanlı telemetri veri alımı, sıkı şema doğrulaması, bellek içi sınırlı kapasiteli halka tampon depolaması ve REST API katmanını sağlar.

---

## 1. Mimari ve Bileşenler

| Dosya | Sorumluluk |
| :--- | :--- |
| `backend/schemas.py` | `contracts/telemetry_schema.json` (v1.0.0) ile tam uyumlu Pydantic v2 modelleri (`Location`, `TrafficMetrics`, `AirQualityMetrics`, `EnergyMetrics`, `TelemetryEvent`, `TelemetryBatchRequest`, `IngestResponse`, `AnomalyRecord`, `ZoneSummary`, `DashboardSummaryResponse`, `HealthResponse`, `ErrorResponse`). |
| `backend/store.py` | `threading.Lock` ile korunan, `collections.deque(maxlen=...)` tabanlı, `event_id` ve `(event_id, metric_name)` idempotency destekli bellek içi veri deposu (`TelemetryStore`). |
| `backend/main.py` | CORS ara katmanı, ham stack trace sızdırmayan yapılandırılmış hata yakalayıcılar (`ErrorResponse`) ve tüm REST uçlarını barındıran FastAPI uygulaması (`app`). |

---

## 2. Çalıştırma Kılavuzu

Proje kök dizininden (`CityMind/`) geliştirme sunucusunu başlatmak için:

```powershell
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Sunucu ayağa kalktıktan sonra etkileşimli API dokümantasyonuna şu adreslerden erişilebilir:
- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Sağlık Kontrolü:** `http://127.0.0.1:8000/health`

### Yapılandırma (Ortam Değişkenleri)

| Değişken | Varsayılan | Açıklama |
| :--- | :--- | :--- |
| `CITYMIND_DB_PATH` | boş | Verilirse telemetri ve anomaliler bu SQLite dosyasında saklanır ([ADR-0011](../contracts/adr/0011-sqlite-persistence.md)). |
| `CITYMIND_API_KEY` | boş | Tanımlıysa `POST` uçları `X-API-Key` başlığı ister, yoksa 401 döner. Simülatörler aynı değişkeni okuyup başlığı ekler. |
| `CITYMIND_CORS_ORIGINS` | yerel adresler (`localhost`, `127.0.0.1`, her port) | Virgülle ayrılmış izin verilen CORS origin listesi (örn. `http://localhost:3000,http://localhost:5173`). |
| `CITYMIND_MAX_TELEMETRY_BUFFER` | `10000` | Bellek içi telemetri halka tamponunun maksimum kayıt kapasitesi. |
| `CITYMIND_MAX_ANOMALY_BUFFER` | `5000` | Bellek içi anomali halka tamponunun maksimum kayıt kapasitesi. |
| `CITYMIND_LOG_LEVEL` | `INFO` | Uygulama log seviyesi (`DEBUG`, `INFO`, `WARNING`, `ERROR`). |

### Anomali tespiti

Alımda depoya yeni eklenen her olay `ml.StreamingAnomalyDetector`'dan geçer ve
yalnızca anomali sonuçları saklanır. Tekrar gönderilen olay, telemetri
tamponunda durduğu sürece yeniden değerlendirilmez. Kurallar
[ADR-0005](../contracts/adr/0005-inline-anomaly-detection.md) içindedir.

---

## 3. REST API Endpoint Özeti

| Metod | Yol | Durum Kodu | Sorgu Parametreleri | İstek / Yanıt Modelleri | Açıklama |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | `200 OK` | — | — / `HealthResponse` | Servis sağlık durumu ve aktif depo kayıt sayaçları. |
| `POST` | `/api/v1/telemetry` | `201 Created` | — | `TelemetryEvent` / `IngestResponse` | Tekil sensör telemetrisini doğrular ve idempotent saklar. |
| `POST` | `/api/v1/telemetry/batch` | `201 Created` | — | `TelemetryBatchRequest` / `IngestResponse` | `1..500` adet telemetri olayını toplu doğrular ve saklar (`>500` için `413`). |
| `GET` | `/api/v1/telemetry/latest` | `200 OK` | `zone_id`, `sensor_type`, `limit` (`1..1000`) | — / `TelemetryListResponse` | En güncel telemetri olaylarını `timestamp` azalan sırada döndürür. |
| `GET` | `/api/v1/dashboard/summary` | `200 OK` | — | — / `DashboardSummaryResponse` | Şehir geneli, sensör tipi ve bölge bazlı KPI özetlerini döndürür. |
| `GET` | `/api/v1/anomalies` | `200 OK` | `zone_id`, `sensor_type`, `severity`, `limit` (`1..1000`) | — / `AnomalyListResponse` | Tespit edilen anomalileri `detected_at` azalan sırada listeler. |
| `POST` | `/api/v1/anomalies` | `201 Created` | — | `AnomalyRecord` / `AnomalyRecord` | ML anomali sonucunu `(event_id, metric_name)` anahtarıyla idempotent saklar. |

---

## 4. Doğrulama ve Hata Yönetimi

- Tüm girdi modelleri `extra="forbid"` (`additionalProperties: false`) kuralıyla çalışır; beklenmeyen alanlar, sınır dışı metrikler (örn. negatif `load_kw`, `voltage_v <= 0`, `aqi > 500`), uyumsuz `sensor_type`/`metrics` eşleşmeleri veya UTC olmayan zaman damgaları HTTP `422` (`VALIDATION_ERROR`) ile reddedilir.
- Hata yanıtları istemciye ham stack trace sızdırmadan standart `ErrorResponse` zarfıyla döner.
- Birim/entegrasyon testlerinde veri izolasyonu sağlamak için `from backend.main import store; store.clear()` kullanılabilir veya `create_app(TelemetryStore(...))` ile izole bir uygulama örneği oluşturulabilir.
