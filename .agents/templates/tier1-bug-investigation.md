# [Kademe 1 — Hata İncelemesi] <Hata Başlığı>

- **Hedef Subagent:** `citymind-debugger`
- **Model:** `"Gemini Hydrogen (XHigh)"`
- **Çalışma Alanı Modu (`Workspace`):** `"inherit"` (paralel inceleme varsa `"branch"`)
- **İzin Verilen Dizinler:** `<yalnızca etkilenen modül/dosyalar>`

## 1. Belirti ve Yeniden Üretim Adımları
- Gözlemlenen davranış vs. beklenen davranış:
- Tam yeniden üretim komutları veya adım sırası:
- Sıklık (deterministik / aralıklı / yük altında):

## 2. Etkilenen Modüller ve Kanıtlar
- Şüphelenilen dosyalar / servisler:
- İlgili loglar, yığın izleri (stack trace), metrikler veya başarısız test çıktısı:

## 3. Hipotezler ve Kısıtlar
- Başlangıç hipotezleri (varsa — varsayma, kanıtla doğrula):
- `contracts/` dosyalarını sessizce değiştirme; kontrat hatası varsa `citymind-architect` için işaretle.
- Hataları sessiz geri dönüşlerle veya geniş hata yakalama bloklarıyla gizleme.

## 4. Kök Neden ve Düzeltme Gereksinimleri
- En küçük kök nedeni somut kanıtla izole et.
- Etkilenen kapsam içinde en küçük cerrahi düzeltmeyi uygula.
- Alakasız refaktör yapma.

## 5. Regresyon Testi ve Doğrulama Beklentileri
- [ ] Düzeltme öncesi hata yeniden üretimi doğrulandı (aralıklıysa belgelendi)
- [ ] Düzeltme sonrası doğrulama temiz geçti
- [ ] Minimal regresyon testi eklendi veya `citymind-qa-tester` için tarif edildi
- Yapılandırılmış raporu döndür: **Özet**, **Değişen Dosyalar**, **Doğrulama Çıktısı**, **Riskler / Sonraki Adımlar**.
