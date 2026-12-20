# [Kademe 1 — Mimari / ADR] <Görev Başlığı>

- **Hedef Subagent:** `citymind-architect`
- **Model:** `"Gemini Hydrogen (XHigh)"`
- **Çalışma Alanı Modu (`Workspace`):** `"inherit"` (paylaşılan kontratlarda paralel çalışma varsa `"branch"`)
- **İzin Verilen Dizinler:** `contracts/`, `docs/adr/`

## 1. Problem ve Hedefler
- Hangi mimari karara veya modüller arası kontrata ihtiyaç var?
- Bu karar CityMind için hangi somut problemi çözüyor?

## 2. Kısıtlar ve Kapsam Dışı Öğeler
- Teknoloji yığını / performans / gecikme / güvenilirlik kısıtları:
- Güvenlik / gizlilik / işletim kısıtları:
- Bu görev için açıkça kapsam dışı olanlar:

## 3. Tanımlanacak Alan Arayüzleri ve Şemalar
Etkilenen sınırları listele (`simulator` ↔ `backend` ↔ `ml` ↔ `dashboard`):
- Olay zarfları / sensör telemetri şemaları (trafik, hava kalitesi, enerji)
- REST / WebSocket API kontratları ve hata zarfları
- ML çıkarım, anomali uyarısı ve tahmin veri yükü şemaları
- Sürümleme ve geriye dönük uyumluluk kuralları

## 4. Değerlendirilecek Alternatifler ve Ödünleşimler
- Seçenek A:
- Seçenek B:
- Temel değerlendirme ölçütleri (yalınlık, gecikme, genişletilebilirlik, test edilebilirlik):

## 5. Beklenen Çıktılar
- [ ] `docs/adr/` (veya `contracts/adr/`) altında ADR dokümanları
- [ ] `contracts/` altında sürümlenmiş şema/kontrat tanımları
- [ ] Net sahiplik sınırları ve önerilen Kademe 2 görevlendirme sırası

## 6. Doğrulama Ölçütleri
- Tüm alanlar veri tipi, birim, ISO-8601 UTC zaman damgası ve örnek içerir.
- Tutarlılık/şema doğrulama kontrolleri (varsa) başarıyla geçer.
- Yapılandırılmış raporu döndür: **Özet**, **Değişen Dosyalar**, **Doğrulama Çıktısı**, **Riskler / Sonraki Adımlar**.
