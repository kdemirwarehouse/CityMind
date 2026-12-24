# Docker ile çalıştırma

```sh
docker compose up --build
```

Ardından <http://localhost:8000/dashboard/> adresini açın. İlk açılışta yol ağı
OpenStreetMap'ten indirilip `build/firat-v2/` altında hazırlanır (internet
gerekir); sonraki açılışlarda bu dosyalar kullanılır. Harita verisi
© OpenStreetMap contributors, ODbL 1.0.

- Port doluysa `CITYMIND_PORT` ortam değişkenini verin (örn. `8010`).
- Yazma uçlarını korumak için `CITYMIND_API_KEY` tanımlayın.
- Telemetri `citymind-data` biriminde saklanır; `docker compose down -v` siler.
- Servis yalnızca bu bilgisayardan (`127.0.0.1`) erişilebilir.
- Compose simülasyon çalıştırmaz. Haritaya canlı veri göndermek için
  [ekran belgesindeki](../dashboard/README.md) koşu komutunu yerel ortamda
  kullanın veya bitmiş bir koşuyu ekrandan açın.
