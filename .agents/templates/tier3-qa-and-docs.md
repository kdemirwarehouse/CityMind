# [Kademe 3 — QA / Dokümantasyon] <Görev Başlığı>

- **Hedef Subagent:** `<citymind-qa-tester | citymind-docs-writer>`
- **Model:** `"Gemini Carbon (Low)"`
- **Çalışma Alanı Modu (`Workspace`):** `<"inherit" | diğer yazıcılarla paralel çalışıyorsa "share">`
- **Görev Tipi:** `<Birim Testleri | Entegrasyon Testleri | Fixture/Mock | Lint/Tip Kontrolü | README | API/Şema Dokümantasyonu | Runbook | Changelog>`
- **İzin Verilen Dizinler:** `<tam test/, fixture/, docs/ veya README yolları>`

## 1. Hedef Modül ve Kaynak Dosyalar
- Doğruluk kaynağı olarak okunacak kaynak dosyalar / kontratlar:
- Oluşturulabilecek veya düzenlenebilecek dosyalar:

## 2. Kontrol Listesi (QA veya Dokümantasyon)
- **`citymind-qa-tester` için:**
  - [ ] Mutlu yolu, sınır değerlerini, geçersiz girdileri ve hata durumlarını kapsa
  - [ ] Fixture'ları deterministik ve kontrat uyumlu tut
  - [ ] Testleri geçirmek için üretim kaynak kodunu değiştirme
- **`citymind-docs-writer` için:**
  - [ ] Her yolun, komutun, endpoint'in, ortam değişkeninin ve şema alanının çalışma alanında var olduğunu doğrula
  - [ ] Göreli markdown bağlantılarının çözümlendiğini kontrol et
  - [ ] Davranış uydurma ve kaynak kodu/kontratları düzenleme

## 3. Doğrulama Komutları
- `<test / lint / tip kontrolü / bağlantı kontrolü komutları>`

## 4. Çıktı Formatı
Yapılandırılmış raporu döndür: **Özet**, **Değişen Dosyalar**, **Doğrulama Çıktısı**, **Riskler / Sonraki Adımlar**.
