# CityMind Agents Plugin Kuralları

- Her `invoke_subagent` çağrısında `Model` argümanını görev kademesine uygun olarak her zaman açıkça belirt:
  - Kademe 1 (`citymind-architect`, `citymind-debugger`): `"Gemini Hydrogen (XHigh)"`
  - Kademe 2 (`citymind-simulator-dev`, `citymind-backend-dev`, `citymind-ml-dev`, `citymind-frontend-dev`): karmaşık durum yönetimi, streaming, ML veya harita mantığı için `"Gemini Carbon (High)"`; standart endpoint, veri üreteci veya arayüz bileşenleri için `"Gemini Carbon (Medium)"`
  - Kademe 3 (`citymind-qa-tester`, `citymind-docs-writer`): `"Gemini Carbon (Low)"`
- Kontrat öncelikli geliştirmeyi uygula: paralel servis geliştirmesi başlamadan önce modüller arası şemalar, olay zarfları ve API spesifikasyonları `citymind-architect` tarafından `contracts/` altında tanımlanmalı veya güncellenmelidir.
- Düzenlemeleri kesinlikle her subagent'ın atandığı alan yoluyla (`simulator/`, `backend/`, `ml/`, `dashboard/`, `contracts/`, `docs/`) sınırla. Başka bir alanın dosyalarını sessizce değiştirme; alanlar arası ihtiyaçları devir raporunda belirt.
- Tüm çalışma alanı dokümanları, agent yönergeleri, şablonlar ve kullanıcı yanıtlarını Türkçe yaz; teknik kod/şema tanımlayıcılarını ve Antigravity API/`Model` parametrelerini standart biçiminde koru.
- Her subagent'tan dört bölümden oluşan yapılandırılmış bir devir raporu iste: **Özet**, **Değişen Dosyalar**, **Doğrulama Çıktısı** ve **Riskler / Sonraki Adımlar**.
