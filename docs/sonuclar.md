# Sonuçlar ve görseller

[← README](../README.md)

## Ana soru

**Ana soru:** Fırat kampüsü çevresinde trafik ışıklarını daha akıllı
yönetirsek bekleme süresi azalır mı?

**Simülasyondaki cevap: evet.** Kuyruğa göre değişen ışık, sabit süreli ışığa
kıyasla dört talep profilinin hepsinde ortalama beklemeyi azalttı. Bu, sahada
da aynı sonucun alınacağını göstermez: talep sentetiktir ve sabit süreler
gerçek faz süreleri değil, SUMO'nun ürettiği sürelerdir.

**Pekiştirmeli öğrenme (RL) basit kuraldan iyi olmadı.** RL de sabit süreliyi
geçti, ancak dört profilin hepsinde ortalama beklemesi kuyruk kuralından
yüksek kaldı.

### Işık kontrolü karşılaştırması

![Sabit süreli, kuyruğa göre ve RL ile ışık kontrolünün bekleme, kuyruk, varan ve yarım kalan yolculuk grafikleri](images/sinyal-karsilastirma.png)

10 tohumun ortalaması; parantez içi sabit süreliye göre farktır.
**Trafik talebi sentetiktir.** © OpenStreetMap contributors.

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

Dikkat edilmesi gerekenler:

- `morning` profilinde kural ve RL, sabit süreliye göre 10 tohumun 8'inde daha
  iyi, 2'sinde daha kötüdür.
- RL, tohum tohum bakıldığında kuyruk kuralını `low` profilinde 10 tohumun
  1'inde, `normal` ve `evening` profillerinde 2'sinde geçti; `morning`
  profilinde hiçbirinde geçemedi.
- RL tablosu bir kez, önceden sabitlenen ayarlarla 120 koşuda eğitildi
  (tohum 101-220). Sonuç görüldükten sonra ayar değiştirilmedi
  ([ADR-0009](../contracts/adr/0009-rl-signal-control.md)).
- Varan araç sayısındaki artış küçüktür. 900 saniye sonunda yolda olan
  araçlar "yarım kalan" sayılır.
- Kural 10 s en az yeşil ve 6 s sarı süresini korur. Yaya fazı modellenmedi.
- Işıkların varlığı OSM kaydına dayanır, [sahada doğrulanmadı](asama-3-kavsak-listesi.md).

Yöntem ve sabitlenen ölçüm düzeni [ADR-0008](../contracts/adr/0008-signal-control-comparison.md)
içindedir. Yeniden üretmek için (ilk komut yalnızca tabloyu baştan eğitmek
istenirse gerekir):

```sh
python -m simulator.sumo.train
python -m simulator.sumo.compare
python -m scripts.signal_report
```

### Anomali tespiti

![Yakalanan ve kaçan anomaliler ile yanlış alarmlar](images/anomali.png)

<!-- anomali-tablosu:basla -->
| Eklenen anomali | Olay | Yakalanan | Yanlış alarm |
| --- | ---: | ---: | ---: |
| olayların %5'i | 5760 | 257/292 (%88) | 29/5468 (%0.5) |
| yok | 5760 | – | 21/5760 (%0.4) |
<!-- anomali-tablosu:bitir -->

Tohum 11-15, her biri 96 adımlık bir gün. **Sensör verisi ve anomaliler
sentetiktir**; sonuçlar gerçek sensörlerdeki başarıyı göstermez. Yöntem
[ADR-0006](../contracts/adr/0006-trend-aware-anomaly-score.md) içindedir.
Yeniden üretmek için:

```sh
python -m scripts.anomaly_report
```

### Ambulansa yeşil öncelik

![Ambulansın varış süresi ve diğer araçların beklemesi, akıllı ışık kapalı ve açık](images/ambulans.png)

Kurgusal bir hasta nakli (Anadolu Hastanesi çevresi → Fırat Üniversitesi
Hastanesi, 3,4 km, 5 ışık). "Açık" durumda sabit program aynen çalışır,
yalnızca yaklaşan ambulansa yeşil verilir. **Trafik talebi sentetiktir**, faz
süreleri gerçek değildir, ışıklar sahada doğrulanmadı. © OpenStreetMap
contributors.

<!-- ambulans-tablosu:basla -->
| Profil | Akıllı ışık | Ambulans varışı (s) | Ambulans beklemesi (s) | Diğer araçların beklemesi (s) | Duran araç | Varan diğer araç |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `low` | Kapalı | 361.6 | 111.5 | 13.2 | 1.2 | 50.8 |
| `low` | Açık | 242.0 (-33%) | 6.0 (-95%) | 12.8 (-3%) | 1.1 (-12%) | 50.9 (+0%) |
| `normal` | Kapalı | 360.8 | 110.6 | 13.8 | 2.4 | 102.7 |
| `normal` | Açık | 245.4 (-32%) | 7.9 (-93%) | 13.2 (-4%) | 2.2 (-9%) | 103.1 (+0%) |
| `evening` | Kapalı | 360.9 | 106.7 | 14.8 | 5.1 | 202.6 |
| `evening` | Açık | 245.4 (-32%) | 5.4 (-95%) | 14.3 (-4%) | 4.8 (-6%) | 202.9 (+0%) |
| `morning` | Kapalı | 362.1 | 110.1 | 17.2 | 8.8 | 296.5 |
| `morning` | Açık | 247.2 (-32%) | 6.8 (-94%) | 16.5 (-4%) | 8.3 (-6%) | 298.1 (+1%) |

Tohum tohum (10 tohum), ışık açıkken kapalıya göre:

| Profil | Ambulans hızlandı / aynı / yavaşladı | Diğerleri az / aynı / çok bekledi | Diğerlerinde en kötü tohum (s) |
| --- | ---: | ---: | ---: |
| `low` | 10 / 0 / 0 | 6 / 0 / 4 | +1.4 |
| `normal` | 10 / 0 / 0 | 9 / 0 / 1 | +0.1 |
| `evening` | 10 / 0 / 0 | 7 / 0 / 3 | +0.9 |
| `morning` | 10 / 0 / 0 | 9 / 0 / 1 | +0.7 |

Kalkış anı taraması (sonradan eklendi): ambulans her tohumda 9 s daha geç çıkar.

| Profil | Varış, kapalı (s) | Varış, açık (s) | Ambulans hızlandı / aynı / yavaşladı | Diğer araç beklemesi, kapalı → açık (s) |
| --- | ---: | ---: | ---: | ---: |
| `low` | 356.8 | 237.4 (-33%) | 10 / 0 / 0 | 13.1 → 12.2 |
| `normal` | 356.8 | 238.7 (-33%) | 10 / 0 / 0 | 13.8 → 12.9 |
| `evening` | 354.3 | 237.2 (-33%) | 9 / 0 / 0 | 15.4 → 14.6 |
| `morning` | 357.0 | 240.3 (-33%) | 10 / 0 / 0 | 17.8 → 16.5 |

`evening`, ışık kapalı: tohum 9 ambulans 900 s içinde varamadı; ambulans ortalamalarına girmedi.

`evening`, ışık açık: tohum 9 ambulans 900 s içinde varamadı; ambulans ortalamalarına girmedi.
<!-- ambulans-tablosu:bitir -->

Nasıl okunmalı:

- Ana ölçümde ambulans hep 300. saniyede çıkar; kapalıyken süresi tohumdan
  tohuma neredeyse değişmez. **Kazancın büyüklüğünü kalkış taramasıyla birlikte
  okuyun.**
- Tek rota ölçüldü. Ambulans kırmızıda geçmez, diğer araçlar yol açmaz.
- Diğer araçların ortalaması belirgin değişmedi; bazı tohumlarda biraz arttı.
- Kayıtlı koşu harita ekranında `ambulance.html` sayfasından oynatılır.

Yöntem [ADR-0012](../contracts/adr/0012-ambulance-priority.md) içindedir.
Yeniden üretmek için:

```sh
python -m simulator.sumo.ambulance
python -m scripts.ambulance_report
```

### Kampüs ring hattı

**Ring ne sıklıkla kalkarsa yolcu ne kadar bekler?** Modellenen turda bekleme,
sefer aralığının yaklaşık yarısıdır. Sık sefer beklemeyi kısaltır ama daha çok
araç ister. **Işık yöntemi ring süresini ve yolcu beklemesini değiştirmedi**;
yalnızca diğer araçların beklemesini azalttı.

![Modellenen kampüs ring güzergâhı ve durakları](images/ring-hatti.png)

![Sefer sıklığına göre yolcu beklemesi, tur süresi ve diğer araçların beklemesi](images/ring-sonuclari.png)

<!-- ring-tablosu:basla -->
| Sefer sıklığı | Işık | Durakta bekleme (dk) | Araçta süre (dk) | Ring turu (dk) | Gereken araç |
| --- | --- | ---: | ---: | ---: | ---: |
| 5 dk'da bir | Sabit süreli | 2.5 | 10.2 | 30.0 | 7 |
| 5 dk'da bir | Kuyruğa göre | 2.5 | 10.2 | 30.0 | 7 |
| 10 dk'da bir | Sabit süreli | 5.0 | 10.5 | 30.4 | 4 |
| 10 dk'da bir | Kuyruğa göre | 5.0 | 10.5 | 30.4 | 4 |
| 15 dk'da bir | Sabit süreli | 7.6 | 10.4 | 30.2 | 3 |
| 15 dk'da bir | Kuyruğa göre | 7.6 | 10.4 | 30.2 | 3 |
<!-- ring-tablosu:bitir -->

10 tohum ortalaması; "gereken araç" tohumlar arasındaki en büyük değerdir.

- **Gerçek olan:** durak adları ve konumları (© OpenStreetMap contributors),
  durak sırası ([2024 tarihli haber](https://www.elazigfirat.com/haber/19452482/elazig-firat-universitesi-otobus-saatleri-ve-guzergahi-ne-sekilde)).
- **Varsayım:** sefer sıklığı, yolcu sayısı (10 saniyede bir), kapasite (80),
  trafik ve duraklar arası yol. Resmi güzergâh ve tarife bulunamadı.
- İlk denemelerde otobüsler simülasyonda kilitlendi; o sonuçlar kullanılmadı.
  Yapılan iki düzeltme [ADR-0010](../contracts/adr/0010-campus-ring-line.md) içindedir.

Yeniden üretmek için (bilgisayara göre 40 dakika veya daha uzun sürebilir):

```sh
python -m simulator.sumo.ring
python -m scripts.ring_report
```

### Harita ekranı

![Yol yoğunluğu, göstergeler ve anomali listesi olan harita ekranı](images/dashboard.png)

`morning` profilli gerçek bir koşunun son anı (tohum 42). **Trafik talebi
sentetiktir.** Bu koşuda anomali uyarısı çıkmadı. © OpenStreetMap contributors.
Çalıştırma adımları [ekran belgesindedir](../dashboard/README.md).

### Tekrar oynatma

![Zaman çubuğuyla tekrar oynatılan koşunun harita ekranı](images/tekrar-oynatma.png)

`morning` profilli, ana yollar arası (`arterial`) talepli 900 saniyelik gerçek bir
SUMO koşusunun 90 örneğinden 71.'si (tohum 42). **Trafik talebi sentetiktir.**
© OpenStreetMap contributors. Kullanımı [ekran belgesindedir](../dashboard/README.md).

### Yol ağı ve ışıklar

![Fırat Üniversitesi çevresindeki yol ağı ve trafik ışıkları](images/harita.png)

© OpenStreetMap contributors. Işıklı noktaların kimlikleri
[sinyaller.json](images/sinyaller.json) dosyasındadır. Konumlar sahada
doğrulanmadı. Ayrıntılar [pilot raporunda](firat-pilot.md).

![sumo-gui: kuyruk kuralıyla yönetilen kavşak grubu](images/sumo-gui.png)

`sumo-gui` görüntüsü: kuyruk kuralıyla yönetilen C grubu (K8–K10) çevresi.
Kırmızı ve yeşil çizgiler ışıkların o anki durumudur; araçlar 3 kat büyük
çizilmiştir. **Trafik talebi sentetiktir.** © OpenStreetMap contributors.
Yeniden almak için (masaüstü oturumu gerekir): `python -m scripts.gui_snapshot`.

### Dört talep profili

![Dört talep profilinde araç sayısı, kuyruk ve ortalama bekleme](images/profiller.png)

**Trafik talebi sentetiktir.** Bu bölüm kısa yolculuklu eski talep modelini
(`local`) gösterir. Araç sayısı profille birlikte artıyor, ancak
**kuyruk ve bekleme bütün örneklerde sıfır.** Bu, kampüs çevresinde bekleme
olmadığı anlamına gelmez. Mevcut talep modelinde yolculuklar çok kısa kalıyor
ve hiçbir rota ışıklı bir noktadan geçmiyor. Bu yüzden ışık karşılaştırması
ana yollar arası uzun yolculuklar (`arterial`) kullanır. Grafiklerin sayıları
[profil-ozeti.json](images/profil-ozeti.json) dosyasındadır.

Görselleri aynı ağ ve SUMO sürümüyle yeniden üretmek için:

```sh
python -m pip install -r requirements-docs.txt
python -m scripts.readme_images
```
