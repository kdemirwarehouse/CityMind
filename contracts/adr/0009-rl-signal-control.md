# ADR-0009 — Pekiştirmeli öğrenme ile sinyal kontrolü

**Kabul edildi · 2026-12-24**

## Yöntem

Tablo tabanlı Q-öğrenme. Ek bağımlılık gerekmez ve öğrenilen tablo depoda
okunabilir JSON olarak durur. Bütün ışıklar tek tabloyu paylaşır.

- **Güvenlik sınırları kural yöntemiyle aynıdır** (ADR-0008): en az 10 s
  yeşil, 60 s üst sınır, ağdaki sarı süresi. Kırmızıda bekleyen yoksa faz
  değişmez. Ajan yalnızca bu sınırlar içinde "sürdür" veya "değiştir" seçer.
- **Karar anı:** en az yeşil dolduktan sonra 5 saniyede bir.
- **Durum:** yeşil kuyruğu, kırmızı kuyruğu (0, 1-2, 3-5, 6-10, 11+) ve
  geçen yeşil süresi (20 s altı, 20-40 s, 40 s ve üstü).
- **Ödül:** iki karar arasında ışıktaki ortalama duran araç sayısının eksisi.
- Eğitimde görülmemiş durumda kural yöntemi uygulanır.

## Eğitim ve değerlendirme

Değerler eğitimden önce sabitlenmiştir: öğrenme oranı 0,1; iskonto 0,95
(5 saniyede bir); keşif oranı 0,3'ten 0,02'ye doğrusal iner.

- Eğitim 30 tur sürer. Her turda dört profilin birer 900 saniyelik koşusu aynı
  tabloyla yapılır, geçişler tur sonunda tabloya işlenir (toplam 120 koşu).
  Tohumlar 101-220'dir.
- Değerlendirme ADR-0008 ile aynı tohumlarda (1-10), keşif ve öğrenme kapalı
  yapılır.
- Sonuç görüldükten sonra ayar değiştirilip yeniden eğitilmez.

## Sınırlar

Tek ağ ve tek sentetik talep deseni üzerinde eğitilir. Başka kavşağa veya
gerçek trafiğe genellendiği gösterilmemiştir.
