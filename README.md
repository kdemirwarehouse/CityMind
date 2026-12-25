# CityMind

Elazığ’daki Fırat Üniversitesi çevresi için bir trafik simülasyonu prototipi:
SUMO koşusu, anomali tespiti, REST API ve harita ekranı. **Yol coğrafyası
OpenStreetMap’ten gelir, araç talebi sentetiktir**; sonuçlar gerçek kampüs
trafiğini göstermez. Trafik ışıklarının varlığı OSM kaydına dayanır,
[sahada doğrulanmadı](docs/asama-3-kavsak-listesi.md).

![Zaman çubuğuyla tekrar oynatılan bir koşunun harita ekranı](docs/images/tekrar-oynatma.png)

Gerçek bir SUMO koşusu (`morning`, tohum 42). © OpenStreetMap contributors.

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
kuraldan iyi olmadı. Sayılar ve sınırları [sonuç belgesindedir](docs/sonuclar.md).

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
