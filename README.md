# CityMind

CityMind, Elazığ’daki Fırat Üniversitesi çevresinde trafiği bilgisayarda
canlandıran bir deneme projesidir (prototip). Araçları
[SUMO](https://eclipse.dev/sumo/) adlı açık kaynak trafik simülatörü hareket
ettirir; sonuçları bir harita ekranında izlersiniz. Projede ayrıca olağan dışı
ölçümleri yakalayan bir bölüm (anomali tespiti) ve verileri başka programlara
açan bir arayüz (REST API) vardır.

**Yollar gerçek, araçlar uydurmadır:** yol haritası OpenStreetMap’ten (herkesin
katkı verdiği açık harita) gelir; kaç aracın ne zaman nereye gideceği ise
bilgisayarda üretilir (**araç talebi sentetiktir**). Bu yüzden sonuçlar gerçek
kampüs trafiğini göstermez. Trafik ışıklarının yeri de OpenStreetMap (OSM)
kaydından alındı, [sahada doğrulanmadı](docs/asama-3-kavsak-listesi.md).

## 3 adımda çalıştırma

Bilgisayarınızda Docker (programı tüm gereksinimleriyle tek pakette çalıştıran
araç) ve internet bağlantısı gerekir.

1. `git clone https://github.com/kdemirwarehouse/CityMind.git; cd CityMind`
2. `docker compose up --build`
3. <http://localhost:8000/dashboard/> adresini açın.

İlk açılışta harita boştur, bu normaldir: ekrana araç verisi göndermeniz veya
daha önce tamamlanmış bir simülasyonu (“bitmiş koşu”) açmanız gerekir. Nasıl
yapılacağı [ekran belgesinde](dashboard/README.md) anlatılır. Ayrıntılar:
[Docker](docs/docker.md), Docker'sız kurulum [aşağıdaki belgede](docs/kullanim.md).

### Windows: tek komutla demo

Docker Desktop açıkken, depo klasöründe (PowerShell):

```powershell
.\scripts\demo.ps1
```

Bu komut dosyası (**betik**) gereken programları başlatır (kullanacağı bağlantı
kapısı, yani **port** doluysa boş olanı seçer), örnek bir simülasyon hazırlar ve
ekranı açar. Hazırlanan sonuç dosyasının tam adresi panoya kopyalanır: ekranda
**Bitmiş koşuyu aç** düğmesine basın, dosya adı kutusuna `Ctrl+V` yapıştırıp
**Oynat** deyin. Örnek simülasyon sonraki açılışlarda tekrar kullanılır;
yenisini üretmek için komuta `-Yeni` ekleyin.

## Kısa sonuç

İki tür trafik ışığı karşılaştırıldı: her zaman aynı sürelerle yanan **sabit**
ışık ve bekleyen araç sırasına (kuyruğa) göre süresini değiştiren **akıllı**
ışık. Az yoğundan çok yoğuna dört trafik düzeyinin (talep profili) hepsinde
akıllı ışık, araçların ortalama beklemesini azalttı. Deneme yanılmayla kendi
kendine öğrenen bir yöntem de (pekiştirmeli öğrenme) denendi; bu basit kuyruk
kuralından daha iyi olmadı. **Trafik talebi sentetiktir** ve **ışıklar sahada
doğrulanmadı**. Sayılar ve sınırları [sonuç belgesindedir](docs/sonuclar.md).

## Harita ekranı

![Yol yoğunluğu, göstergeler ve anomali listesi olan harita ekranı](docs/images/dashboard.png)

Haritadaki yollar üzerlerindeki araç sayısına göre renklenir; renk koyulaştıkça
yol kalabalıktır. Üstte özet sayılar, sağda olağan dışı durum (**anomali**) listesi
vardır. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

![Harita ekranında biten bir koşunun tekrar oynatılması](docs/images/gif-tekrar-oynatma.gif)

Tamamlanmış bir simülasyon, video izler gibi baştan sona oynatılıyor. Hız: **100x** (gerçek süreden 100 kat hızlı). **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Anomali tespiti

![Bir günlük sensör akışında yakalanan ve kaçan anomaliler ile yanlış alarmlar](docs/images/anomali.png)

Şehirdeki sensörlerden bazen bozuk veya tuhaf değerler gelebilir. Bunları
yakalayan bölümü (dedektör) sınamak için sensör verisine bilerek bozuk değerler
eklenir ve kaçının yakalandığı sayılır. Bu veri trafik simülasyonundan değil,
ayrı bir programın ürettiği yapay sensör verisinden (**sentetik** sensör üreteci)
gelir. Dedektör “normalin” ne olduğunu geçmiş verilerden öğrendiği için günün
başında henüz alarm vermez. Tabloda “yanlış alarm”, sorun yokken verilen
uyarıdır.

<!-- anomali-tablosu:basla -->
| Eklenen anomali | Olay | Yakalanan | Yanlış alarm |
| --- | ---: | ---: | ---: |
| olayların %5'i | 5760 | 257/292 (%88) | 29/5468 (%0.5) |
| yok | 5760 | – | 21/5760 (%0.4) |
<!-- anomali-tablosu:bitir -->

## Akıllı sinyal kontrolü

![Sabit süreli, kuyruğa göre ve RL ile ışık kontrolünün karşılaştırması](docs/images/sinyal-karsilastirma.png)

Aynı trafik üç ışık yöntemiyle ayrı ayrı denendi: sabit süreli, kuyruğa göre ve
pekiştirmeli öğrenme (grafikte kısaca RL). Bekleme süresi ve duran araç sayısı
ne kadar düşükse o kadar iyidir. **Trafik talebi sentetiktir**, ışıkların yanma
süreleri (faz süreleri) gerçek değildir ve ışıklar sahada doğrulanmadı.

Tabloda `low`, `normal`, `evening`, `morning` sırasıyla az, normal, akşam ve
sabah trafiğini anlatır; sabah en kalabalık olanıdır. “Varan” hedefine ulaşan,
“yarım kalan” süre bittiğinde hâlâ ulaşamamış araçtır.

<!-- sinyal-tablosu:basla -->
| Profil | Yöntem | Bekleme (s) | Duran araç | Varan | Yarım kalan |
| --- | --- | ---: | ---: | ---: | ---: |
| `low` | Sabit süreli | 13.3 | 1.1 | 50.9 | 24.1 |
| `low` | Kuyruğa göre | 5.3 (-60%) | 0.5 (-59%) | 51.6 (+1%) | 23.4 (-3%) |
| `low` | Pekiştirmeli öğrenme | 5.6 (-58%) | 0.5 (-58%) | 51.4 (+1%) | 23.6 (-2%) |
| `normal` | Sabit süreli | 13.8 | 2.3 | 102.4 | 47.6 |
| `normal` | Kuyruğa göre | 5.0 (-64%) | 0.8 (-63%) | 104.2 (+2%) | 45.8 (-4%) |
| `normal` | Pekiştirmeli öğrenme | 5.3 (-62%) | 0.9 (-61%) | 103.9 (+1%) | 46.1 (-3%) |
| `evening` | Sabit süreli | 15.2 | 5.1 | 202.0 | 98.0 |
| `evening` | Kuyruğa göre | 5.1 (-67%) | 1.7 (-66%) | 207.9 (+3%) | 92.1 (-6%) |
| `evening` | Pekiştirmeli öğrenme | 6.4 (-58%) | 2.1 (-58%) | 207.5 (+3%) | 92.5 (-6%) |
| `morning` | Sabit süreli | 18.1 | 9.1 | 296.3 | 153.7 |
| `morning` | Kuyruğa göre | 9.1 (-50%) | 4.6 (-50%) | 302.0 (+2%) | 148.0 (-4%) |
| `morning` | Pekiştirmeli öğrenme | 9.6 (-47%) | 4.8 (-47%) | 301.1 (+2%) | 148.9 (-3%) |
<!-- sinyal-tablosu:bitir -->

Her durum 10 kez, her seferinde farklı bir rastgele trafikle denendi ve
ortalaması alındı (10 tohumun ortalaması). **“Tohum”**, rastgele trafiği üreten
başlangıç sayısıdır: aynı tohum, birebir aynı trafiği verir. Parantez içindeki
yüzde, sabit süreli ışığa göre farktır.

![Aynı trafikte sabit ışık ve akıllı ışık yan yana, altında anlık bekleme](docs/images/gif-isik.gif)

Solda ve sağda aynı araçlar, aynı anda, aynı yoldan yola çıkar (aynı talep ve
tohum); tek fark ışıkların yönetimidir. Solda sabit ışık, sağda kuyruğa göre
değişen (akıllı) ışık vardır. Alttaki sayı, o anda araçların ortalama kaç
saniyedir beklediğidir. Bu tek bir denemedir (koşu); 10 denemenin ortalamaları
yukarıdaki tablodadır. Hız: **20x**. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Tekrar oynatma

![Zaman çubuğuyla tekrar oynatılan bir koşunun harita ekranı](docs/images/tekrar-oynatma.png)

Tamamlanmış bir simülasyon (bitmiş koşu) ekrandan açılıp alttaki zaman
çubuğuyla ileri geri izlenebilir.
**Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Ambulans senaryosu

![Ambulans, yeşil öncelik kapalı ve açıkken](docs/images/gif-ambulans.gif)

Ambulans yaklaşırken ışığın ona yeşil yanması (yeşil öncelik) denendi. Üstte
öncelik kapalı, altta açık; ikisinde de trafik aynıdır. Bu örnekte ambulans
öncelik açıkken daha erken varır. Bu tek bir denemedir (koşu);
[10 denemelik (tohumluk) sonuçlarda](docs/sonuclar.md) fark denemeden denemeye
değişir. Hız: **40x**. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Yol ağı ve ışıklar

![Fırat Üniversitesi çevresindeki yol ağı ve trafik ışıkları](docs/images/harita.png)

Simülasyonun kullandığı yollar ve trafik ışığı olan noktalar. Işık kayıtları
OpenStreetMap'ten gelir ve [sahada doğrulanmadı](docs/asama-3-kavsak-listesi.md).
© OpenStreetMap contributors.

![sumo-gui: kuyruk kuralıyla yönetilen kavşak grubu](docs/images/sumo-gui.png)

Simülatör SUMO’nun kendi penceresinden (sumo-gui) bir grup kavşak: kırmızı ve
yeşil çizgiler ışığın o anki durumudur, araçlar görünsün diye 3 kat büyük
çizilmiştir. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Talep profilleri

![Dört talep profilinde araç sayısı, kuyruk ve ortalama bekleme](docs/images/profiller.png)

Bu grafik dört trafik düzeyini (az, normal, akşam, sabah) karşılaştırır. Trafik
yoğunlaştıkça araç sayısı artıyor, ama kuyruk ve bekleme hep sıfır görünüyor.
Bunun nedeni, bu eski denemede yolculukların çok kısa olması ve hiçbir aracın
yolunun trafik ışığından geçmemesidir; kampüste bekleme olmadığı anlamına
gelmez. **Trafik talebi sentetiktir.**

## Ring hattı

![Modellenen kampüs ring güzergâhı ve durakları](docs/images/ring-hatti.png)

Ring, kampüs içinde durak durak dolaşan servis hattıdır. Durak adları ve
konumları OpenStreetMap'ten alındı; duraklar arasında çizilen yol resmi
güzergâh değildir. © OpenStreetMap contributors.

![Sefer sıklığına göre yolcu beklemesi, tur süresi ve diğer araçların beklemesi](docs/images/ring-sonuclari.png)

Seferler sıklaştıkça yolcu durakta daha az bekler, ama daha çok servis aracı
gerekir. Sefer sıklığı, yolcu sayısı ve **trafik talebi sentetiktir**.

![Ring araçlarının güzergâhta ilerlemesi ve duraklarda bekleyen yolcular](docs/images/gif-ring.gif)

Ring araçları (turuncu) güzergâhta dolaşıyor; kırmızı sayılar durakta bekleyen
yolculardır. Bu örnekte 5 dakikada bir sefer kalkar. Güzergâh resmi değildir;
sefer sıklığı ve yolcu sayısı da uydurmadır (sentetiktir). Hız: **50x**. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Belgeler

Daha fazlasını merak edenler için:

- [Sonuçlar ve görseller](docs/sonuclar.md)
- [Mimari, kurulum, komutlar ve testler](docs/kullanim.md)
- [Docker](docs/docker.md)
- [Backend](backend/README.md), [harita ekranı](dashboard/README.md), [simülatör](simulator/README.md), [ML](ml/README.md), [kontratlar](contracts/README.md)

## Yol haritası

Henüz yapılmayanlar: ring servisinin gerçek sefer saatleri, gerçek yolcu sayımı
ve üç boyutlu (3B) görüntüleme.

## Lisans

Kod [MIT](LICENSE) lisansıyla serbestçe kullanılabilir. Harita verisi [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright);
ayrıntı [NOTICE.md](NOTICE.md).
