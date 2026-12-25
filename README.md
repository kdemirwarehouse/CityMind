# CityMind

Elazığ’daki Fırat Üniversitesi çevresi için bir trafik simülasyonu prototipi:
SUMO koşusu, anomali tespiti, REST API ve harita ekranı. **Yol coğrafyası
OpenStreetMap’ten gelir, araç talebi sentetiktir**; sonuçlar gerçek kampüs
trafiğini göstermez. Trafik ışıklarının varlığı OSM kaydına dayanır,
[sahada doğrulanmadı](docs/asama-3-kavsak-listesi.md).

## 3 adımda çalıştırma

Docker ve internet bağlantısı gerekir.

1. `git clone https://github.com/kdemirwarehouse/CityMind.git; cd CityMind`
2. `docker compose up --build`
3. <http://localhost:8000/dashboard/> adresini açın.

İlk açılışta harita boştur; canlı veri göndermek veya bitmiş bir koşuyu açmak
için [ekran belgesine](dashboard/README.md) bakın. Ayrıntılar:
[Docker](docs/docker.md), Docker'sız kurulum [aşağıdaki belgede](docs/kullanim.md).

### Windows: tek komutla demo

Docker Desktop açıkken, depo klasöründe (PowerShell):

```powershell
.\scripts\demo.ps1
```

Betik servisleri başlatır (port doluysa boş port seçer), bitmiş bir demo koşusu
hazırlar ve ekranı açar. Koşu dosyasının tam yolu panoya kopyalanır: ekranda
**Bitmiş koşuyu aç** düğmesine basın, dosya adı kutusuna `Ctrl+V` yapıştırıp
**Oynat** deyin. Hazır koşu tekrar kullanılır; yenisi için `-Yeni` ekleyin.

## Kısa sonuç

Simülasyonda kuyruğa göre değişen ışık, sabit süreliye kıyasla dört talep
profilinde de ortalama beklemeyi azalttı. Pekiştirmeli öğrenme bu basit
kuraldan iyi olmadı. **Trafik talebi sentetiktir** ve **ışıklar sahada
doğrulanmadı**. Sayılar ve sınırları [sonuç belgesindedir](docs/sonuclar.md).

## Harita ekranı

![Yol yoğunluğu, göstergeler ve anomali listesi olan harita ekranı](docs/images/dashboard.png)

Yollar araç yoğunluğuna göre renklenir; üstte göstergeler, sağda anomali listesi
vardır. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

![Harita ekranında biten bir koşunun tekrar oynatılması](docs/images/gif-tekrar-oynatma.gif)

Biten bir koşu harita ekranında baştan sona oynatılır. Hız: **100x**. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Anomali tespiti

![Bir günlük sensör akışında yakalanan ve kaçan anomaliler ile yanlış alarmlar](docs/images/anomali.png)

Sensör verisine bilerek bozuk değerler eklenir ve dedektörün hangilerini
yakaladığı sayılır. Bu veri trafik simülasyonundan değil, sentetik sensör
üretecinden gelir; günün başında dedektör henüz yeterli geçmiş toplamadığı için
alarm vermez.

<!-- anomali-tablosu:basla -->
| Eklenen anomali | Olay | Yakalanan | Yanlış alarm |
| --- | ---: | ---: | ---: |
| olayların %5'i | 5760 | 257/292 (%88) | 29/5468 (%0.5) |
| yok | 5760 | – | 21/5760 (%0.4) |
<!-- anomali-tablosu:bitir -->

## Akıllı sinyal kontrolü

![Sabit süreli, kuyruğa göre ve RL ile ışık kontrolünün karşılaştırması](docs/images/sinyal-karsilastirma.png)

Aynı trafik üç ışık yöntemiyle koşuldu; beklemede ve duran araçta düşük değer
iyidir. **Trafik talebi sentetiktir**, faz süreleri gerçek değildir ve ışıklar
sahada doğrulanmadı.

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

10 tohumun ortalaması; parantez içi sabit süreliye göre farktır.

![Aynı trafikte sabit ışık ve akıllı ışık yan yana, altında anlık bekleme](docs/images/gif-isik.gif)

Aynı talep ve tohumla sabit ışık ve kuyruğa göre değişen (akıllı) ışık; bu tek bir koşudur, ortalamalar yukarıdaki tablodadır. Hız: **20x**. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Tekrar oynatma

![Zaman çubuğuyla tekrar oynatılan bir koşunun harita ekranı](docs/images/tekrar-oynatma.png)

Bitmiş bir koşu ekrandan açılıp zaman çubuğuyla ileri geri izlenebilir.
**Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Ambulans senaryosu

![Ambulans, yeşil öncelik kapalı ve açıkken](docs/images/gif-ambulans.gif)

Aynı trafikte ambulans öncelik açıkken daha erken varır (tek koşu; [10 tohumluk sonuçlarda](docs/sonuclar.md) fark koşuya göre değişir). Hız: **40x**. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Yol ağı ve ışıklar

![Fırat Üniversitesi çevresindeki yol ağı ve trafik ışıkları](docs/images/harita.png)

Simülasyonun kullandığı yollar ve ışıklı noktalar. Işık kayıtları
OpenStreetMap'ten gelir ve [sahada doğrulanmadı](docs/asama-3-kavsak-listesi.md).
© OpenStreetMap contributors.

![sumo-gui: kuyruk kuralıyla yönetilen kavşak grubu](docs/images/sumo-gui.png)

Simülatörün kendi penceresinden bir kavşak grubu: kırmızı ve yeşil çizgiler
ışığın o anki durumudur, araçlar 3 kat büyük çizilmiştir. **Trafik talebi
sentetiktir.** © OpenStreetMap contributors.

## Talep profilleri

![Dört talep profilinde araç sayısı, kuyruk ve ortalama bekleme](docs/images/profiller.png)

Araç sayısı profille artıyor ama kuyruk ve bekleme hep sıfır: bu eski kısa
yolculuk modelinde hiçbir rota ışıktan geçmiyor, kampüste bekleme olmadığı
anlamına gelmez. **Trafik talebi sentetiktir.**

## Ring hattı

![Modellenen kampüs ring güzergâhı ve durakları](docs/images/ring-hatti.png)

Durak adları ve konumları OpenStreetMap'ten alındı; aradaki yol resmi güzergâh
değildir. © OpenStreetMap contributors.

![Sefer sıklığına göre yolcu beklemesi, tur süresi ve diğer araçların beklemesi](docs/images/ring-sonuclari.png)

Sık sefer yolcunun beklemesini kısaltır ama daha çok araç ister. Sefer sıklığı,
yolcu sayısı ve **trafik talebi sentetiktir**.

![Ring araçlarının güzergâhta ilerlemesi ve duraklarda bekleyen yolcular](docs/images/gif-ring.gif)

Modellenen ring hattı 5 dakikada bir seferle çalışır; güzergâh resmi değildir, sefer sıklığı ve yolcu talebi de sentetiktir. Hız: **50x**. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.

## Belgeler

- [Sonuçlar ve görseller](docs/sonuclar.md)
- [Mimari, kurulum, komutlar ve testler](docs/kullanim.md)
- [Docker](docs/docker.md)
- [Backend](backend/README.md), [harita ekranı](dashboard/README.md), [simülatör](simulator/README.md), [ML](ml/README.md), [kontratlar](contracts/README.md)

## Yol haritası

Gerçek ring tarifesi ve yolcu sayımı ile 3B görüntüleme henüz yok.

## Lisans

Kod [MIT](LICENSE). Harita verisi [© OpenStreetMap contributors, ODbL 1.0](https://www.openstreetmap.org/copyright);
ayrıntı [NOTICE.md](NOTICE.md).
