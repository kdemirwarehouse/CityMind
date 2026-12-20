---
name: citymind-dispatch
description: >-
  CityMind akıllı şehir görevlerini 3 kademeli Hydrogen/Carbon model matrisine göre
  sınıflandırır, .agents/templates/ altındaki uygun görev şablonunu doldurur ve işi
  invoke_subagent üzerinden ilgili CityMind subagent'ına yönlendirir. Herhangi bir
  CityMind görevini koordine ederken, parçalarken veya subagent'lara delege ederken kullan.
---

# CityMind Görev Yönlendirme Kılavuzu

Bir CityMind görevini subagent'a delege ederken bu beş adımı izle.

## 1. Görev Kademesini Sınıflandır

- **Kademe 1 — Mimari, Kritik Tasarım ve Zorlu Hatalar:**
  - Mimari kararlar, ADR'ler, modüller arası şemalar/kontratlar, güvenlik veya ölçeklenebilirlik ödünleşimleri → `citymind-architect`
  - Zorlu kök neden analizi (eşzamanlılık/yarış durumları, streaming geri basıncı, ML sayısal kararsızlığı, servisler arası hatalar) → `citymind-debugger`
- **Kademe 2 — Geliştirme ve Servis İmplementasyonları:**
  - Karmaşık durum yönetimi, streaming, gerçek zamanlı ML veya etkileşimli harita/katman mantığı için **High** seviyesini kullan.
  - Standart REST endpoint'leri, basit veri üreteçleri, CRUD bağlantıları veya sunum amaçlı arayüz bileşenleri için **Medium** seviyesini kullan.
  - Alan uzmanını seç: `citymind-simulator-dev`, `citymind-backend-dev`, `citymind-ml-dev` veya `citymind-frontend-dev`.
- **Kademe 3 — Basit/Rutin İşler, Testler ve Dokümantasyon:**
  - Birim/entegrasyon testleri, fixture/mock veriler, lint/format/tip kontrolü → `citymind-qa-tester`
  - README, API/şema dokümantasyonu, işletim kılavuzları (runbook), değişiklik kayıtları ve rutin temizlik → `citymind-docs-writer`

## 2. `TypeName` ve Tam `Model` Değerini Seç

| Kademe | `TypeName` | Tam `Model` |
| :--- | :--- | :--- |
| Kademe 1 | `citymind-architect`, `citymind-debugger` | `"Gemini Hydrogen (XHigh)"` |
| Kademe 2 (High) | `citymind-*-dev` | `"Gemini Carbon (High)"` |
| Kademe 2 (Medium) | `citymind-*-dev` | `"Gemini Carbon (Medium)"` |
| Kademe 3 | `citymind-qa-tester`, `citymind-docs-writer` | `"Gemini Carbon (Low)"` |

`invoke_subagent` çağrısında `Model` parametresini hiçbir zaman boş bırakma.

## 3. Uygun Görev Şablonunu Doldur

`.agents/templates/` altındaki ilgili şablonu oku ve doldur:

- Mimari / ADR / Kontratlar → `.agents/templates/tier1-architecture-adr.md`
- Zorlu Hata İncelemesi → `.agents/templates/tier1-bug-investigation.md`
- Özellik / Servis Geliştirme → `.agents/templates/tier2-feature-implementation.md`
- Test / Dokümantasyon / Rutin Temizlik → `.agents/templates/tier3-qa-and-docs.md`

Her görev metninde izin verilen dosya yollarını, referans kontratları/ADR'leri ve çalıştırılacak somut doğrulama komutlarını açıkça belirt.

## 4. `Workspace` Modunu Seç ve Görevi Başlat

- **Sıralı işler veya salt-okunur analiz:** `Workspace: "inherit"`
- **Paralel kod yazan subagent'lar:** Düzenlemelerin çakışmaması için `Workspace: "share"` veya `Workspace: "branch"`
- `TypeName`, `Role`, `Model`, `Workspace` ve doldurulmuş görev şablonunu `Prompt` olarak verip `invoke_subagent` çağrısını yap.
- Aynı görev üzerindeki devam adımları için mevcut `conversationId` ile `send_message` kullan.

## 5. Doğrula ve Sonraki Adımları Zincirle

1. Subagent'ın yapılandırılmış devir raporunu (**Özet**, **Değişen Dosyalar**, **Doğrulama Çıktısı**, **Riskler / Sonraki Adımlar**) incele.
2. Değişikliklerin atanan alan sınırları içinde kaldığını ve `contracts/` kurallarına uyduğunu kontrol et.
3. Modüller arası şema değişikliği ortaya çıktıysa önce `citymind-architect` agent'ını çalıştır.
4. Geliştirme kabul ölçütlerini geçtikten sonra gerekiyorsa `citymind-qa-tester` (`"Gemini Carbon (Low)"`) ve/veya `citymind-docs-writer` (`"Gemini Carbon (Low)"`) agent'larını çalıştır.
