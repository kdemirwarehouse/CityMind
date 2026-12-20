# [Kademe 2 — Geliştirme] <Özellik / Servis Başlığı>

- **Hedef Subagent:** `<citymind-simulator-dev | citymind-backend-dev | citymind-ml-dev | citymind-frontend-dev>`
- **Seviye ve Model:** `<karmaşık durum yönetimi/streaming/ML/harita mantığı için "Gemini Carbon (High)" | standart endpoint/üreteç/arayüz için "Gemini Carbon (Medium)">`
- **Çalışma Alanı Modu (`Workspace`):** `<paralel yazıcılar için "share" veya "branch" | sıralı iş için "inherit">`
- **İzin Verilen Dizinler:** `<simulator/ | backend/ | ml/ | dashboard/>` (kesinlikle bu alanın içinde kal)

## 1. Referans Kontratlar ve ADR'ler
- Bu geliştirmenin uyması gereken `contracts/` ve `docs/adr/` dosyalarını tam yollarıyla listele.

## 2. İşlevsel Gereksinimler
- Geliştirilecek somut davranışların madde listesi.

## 3. İşlevsel Olmayan Gereksinimler
- Performans / geri basınç / bellek sınırları:
- Determinizm / tekrarlanabilirlik / idempotency (uygunsa):
- Hata yönetimi, loglama, erişilebilirlik veya güvenlik gereksinimleri:

## 4. Kapsam Dışı Öğeler / Kısıtlar
- Atanan alan dizini dışındaki dosyalara dokunma.
- Bir kontrat eksikliği veya uyuşmazlığı tespit edersen `contracts/` dosyasını değiştirmek yerine **Riskler / Sonraki Adımlar** bölümünde raporla.

## 5. Kabul Ölçütleri ve Doğrulama Komutları
- [ ] Ölçüt 1
- [ ] Ölçüt 2
- Çalıştırılacak ve raporlanacak komutlar: `<derleme / duman testi / lint / tip kontrolü / hedefli test>`

## 6. Devir Raporu Formatı
Yapılandırılmış raporu döndür: **Özet**, **Değişen Dosyalar**, **Doğrulama Çıktısı**, **Riskler / Sonraki Adımlar**.
