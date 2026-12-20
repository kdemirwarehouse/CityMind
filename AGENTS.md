# CityMind — Çalışma Alanı Agent Kuralları

CityMind, dört ana uygulama alanından ve paylaşılan kontrat/dokümantasyon dizinlerinden oluşan bir akıllı şehir platformudur:

| Dizin | Alan | Birincil Sorumlu |
| :--- | :--- | :--- |
| `simulator/` | Sanal şehir sensör simülatörü (trafik, hava kalitesi, enerji tüketimi) | `citymind-simulator-dev` |
| `backend/` | Gerçek zamanlı veri alımı, streaming/WebSocket katmanı, depolama ve REST API | `citymind-backend-dev` |
| `ml/` | Anomali tespiti ve tahminleme pipeline'ları, özellik mühendisliği ve model servis arayüzleri | `citymind-ml-dev` |
| `dashboard/` | Harita tabanlı web dashboard, canlı telemetri görselleştirme ve uyarı katmanları | `citymind-frontend-dev` |
| `contracts/` | Modüller arası şemalar, olay zarfları, API spesifikasyonları ve ADR'ler | `citymind-architect` |
| `docs/` | Proje dokümantasyonu, işletim kılavuzları (runbook) ve değişiklik kayıtları | `citymind-docs-writer` |

> Not: Uygulama dizinleri yalnızca geliştirme aşaması başladığında oluşturulur. Açıkça istenmediği sürece uygulama kodu iskeleti oluşturulmaz.

## Subagent Öncelikli Delegasyon Politikası

1. **Her somut görevi delege et:** Görevleri `.agents/templates/` altındaki yapılandırılmış şablonlarla `invoke_subagent` üzerinden ilgili uzman subagent'a yönlendir.
2. **`Model` parametresini her zaman açıkça belirt:** Her `invoke_subagent` çağrısında aşağıdaki 3 kademeli yönlendirme tablosundaki tam `Model` değerini geçir.
3. **Paralel yazma işlemleri:** Aynı anda birden fazla kod yazan subagent çalıştırılırken `Workspace: "share"` veya `Workspace: "branch"` kullan. Sıralı görevlerde veya salt-okunur analizlerde `Workspace: "inherit"` kullan.
4. **Devam görevleri:** Aynı görev üzerinde devam ederken yeni bir agent açmak yerine mevcut subagent'ın `conversationId` değeriyle `send_message` kullan.
5. **Yönlendirme kılavuzu:** Çok adımlı işleri parçalarken ve dağıtırken `citymind-dispatch` skill'ini kullan.

## 3 Kademeli Model Yönlendirme Tablosu

| Kademe | Kapsam | Subagent (`TypeName`) | Tam `Model` Parametresi |
| :--- | :--- | :--- | :--- |
| **Kademe 1** | Mimari, ADR'ler, veri kontratları, kritik tasarım | `citymind-architect` | `"Gemini Hydrogen (XHigh)"` |
| **Kademe 1** | Zorlu hata analizi, eşzamanlılık/yarış durumları, streaming/ML kök neden | `citymind-debugger` | `"Gemini Hydrogen (XHigh)"` |
| **Kademe 2 (High)** | Karmaşık durum yönetimi, streaming, ML veya harita mantığı | `citymind-simulator-dev` / `citymind-backend-dev` / `citymind-ml-dev` / `citymind-frontend-dev` | `"Gemini Carbon (High)"` |
| **Kademe 2 (Medium)** | Standart endpoint, veri üreteci, CRUD veya arayüz bileşenleri | `citymind-simulator-dev` / `citymind-backend-dev` / `citymind-ml-dev` / `citymind-frontend-dev` | `"Gemini Carbon (Medium)"` |
| **Kademe 3** | Birim/entegrasyon testleri, fixture/mock veriler, lint/tip kontrolü | `citymind-qa-tester` | `"Gemini Carbon (Low)"` |
| **Kademe 3** | README, API/şema dokümantasyonu, işletim kılavuzu, değişiklik kaydı | `citymind-docs-writer` | `"Gemini Carbon (Low)"` |

## Kontrat Öncelikli Geliştirme ve Mühendislik Kuralları

- **Önce kontrat:** Modüller arası şemalar, olay zarfları, WebSocket yükleri ve API kontratları, paralel servis geliştirmesi başlamadan önce `citymind-architect` tarafından `contracts/` altında tanımlanır.
- **Kesin alan sahipliği:** Subagent'lar yalnızca kendilerine atanan dizin içindeki dosyaları düzenler; başka bir alanı etkileyen değişiklik ihtiyaçlarını doğrudan düzenlemek yerine devir raporunda bildirir.
- **Dil kuralı:** Tüm çalışma alanı dokümanları, agent yönergeleri, şablonlar, ADR açıklamaları ve kullanıcı yanıtları **Türkçe** yazılır; teknik şema/kod tanımlayıcıları ve Antigravity API/`Model` parametreleri standart teknik biçiminde korunur.
- **Doğrulamalı devir raporu:** Her subagent işini bitirdiğinde **Özet**, **Değişen Dosyalar**, **Doğrulama Çıktısı** ve **Riskler / Sonraki Adımlar** başlıklarını içeren yapılandırılmış rapor döndürür.

## Şablonlar ve Skill'ler

- Görev şablonları: `.agents/templates/` ([README.md](.agents/templates/README.md))
- Workspace plugin ve subagent'lar: `.agents/plugins/citymind-agents/`
- Görev dağıtım skill'i: `citymind-dispatch` (`.agents/plugins/citymind-agents/skills/citymind-dispatch/SKILL.md`)
