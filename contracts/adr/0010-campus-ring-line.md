# ADR-0010 — Kampüs ring hattı

**Kabul edildi · 2026-12-24**

## Soru

Ring ne sıklıkla kalkarsa yolcu ne kadar bekler? Kuyruğa göre ışık kontrolü
ring turunu etkiler mi?

## Gerçek olan ve olmayan

| Girdi | Kaynak |
| --- | --- |
| Durak adları ve konumları | OpenStreetMap `highway=bus_stop` (© OpenStreetMap contributors) |
| Durak sırası | [Elazığ Fırat haberi](https://www.elazigfirat.com/haber/19452482/elazig-firat-universitesi-otobus-saatleri-ve-guzergahi-ne-sekilde), 2 Mart 2024, güncelleme 19 Şubat 2025 |
| Duraklar arası yol | SUMO ağında en kısa yol; resmi güzergâh değildir |
| Sefer sıklığı, yolcu sayısı, bekleme süresi, kapasite | **Sentetik varsayım** |

Haber, listenin ring hattına mı yoksa bütün hatlara mı ait olduğunu açıkça
söylemez ve resmi EBUAŞ durak listesi bulunamadı. Yalnızca kampüs içinde kalan
ve OSM'de karşılığı olan duraklar kullanılır. Hat, rektörlük kapısından başlayıp
aynı kapıda biter.

## Senaryo (sonuçlar görülmeden sabitlenmiştir)

- Süre 6300 s. Arka plan trafiği ADR-0008 `arterial`, `normal` (6 s'de bir).
- Otobüs 0. saniyeden itibaren 5, 10 veya 15 dakikada bir kalkar; durakta 20 s
  durur, 80 yolcu alır.
- 1800-3600. saniyeler arasında (ilk otobüsler hattı dolaşmış olsun diye) 10 saniyede bir yolcu gelir. Biniş ve iniş
  durağı tohuma göre seçilir; iniş her zaman hattın ilerisindedir.
- Işık yöntemi sabit süreli ve kuyruğa göre (ADR-0008). Tohumlar 1-10.
- Ölçütler: durakta ortalama bekleme, araçta ortalama süre, yolculuğu
  tamamlayan yolcu, otobüs tur süresi ve sıklığı sağlamak için gereken araç
  sayısı (`tur süresi / sıklık`, yukarı yuvarlanır).

## Deneme sonrası değişiklik

İlk plan arka plan trafiği için `morning` idi. Tek tohumluk deneme, 6300
saniyede ağda kalıcı tıkanma oluştuğunu gösterdi (araç başına ortalama bekleme
200-330 s). Ring sorusu tıkanmış ağda ölçülemeyeceği için `normal` profiline
geçildi. Bu, ilk deneme sonucu görüldükten sonra yapılmış bir değişikliktir.

## Kilitlenme düzeltmesi

İlk 60 koşuda, 5 dakikalık sıklıkta bazı tohumlarda otobüsler dar bir yolda
yaptırılan U dönüşünde birbirini kilitledi. Sonuçlar geçersiz sayıldı. Rota
planlayıcısı U dönüşünden kaçınacak şekilde düzeltildi ve bütün koşular baştan
yapıldı. Bir otobüs 600 saniyeden uzun takılırsa rapor üretilmez.

Düzeltmeden sonraki 60 koşunun birinde (5 dk, kuyruk kuralı, tohum 6) birbirine
çok yakın iki kavşakta otobüsler karşılıklı yol bekleyip kilitlendi. Bütün
koşulara SUMO'nun `--ignore-junction-blocker 60` ayarı eklendi (kavşağı 60
saniyeden uzun tıkayan araç yok sayılır) ve 60 koşu yeniden yapıldı.

## Modelleme kararı

Ağ dönüşümü kampüsün `highway.service` yollarını SUMO'nun `bus` sınıfına
kapatır. Ağ değiştirilmez; ring aracı binek aracın erişim kurallarıyla sürülür,
boyu 12 m ve kapasitesi 80 yolcudur.
