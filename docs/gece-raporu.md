# Gece raporu (25 Aralık 2026, 01.20 – 01.45)

## Yapılanlar

1. **Sağlık kontrolü:** Temiz ortamda kurulum ve testler sorunsuzdu; kodda düzeltilecek bir bozukluk çıkmadı.
2. **Kalıcı veri** (#13): Telemetri ve anomaliler SQLite dosyasında saklanabiliyor.
3. **API güvenliği** (#14): Anahtar tanımlanırsa veri yazmak için anahtar gerekiyor. Tarayıcı erişimi yerel adreslerle sınırlandı.
4. **Tekrar oynatma** (#15): Bitmiş koşu harita ekranında zaman çubuğuyla izlenebiliyor. Ekran görüntüsü gerçek bir koşudan.
5. **Docker** (#16): `docker compose up --build` temiz bir kopyadan denendi; harita açıldı, veri yeniden başlatınca silinmedi.
6. **README** (#18): Kısa özet, görsel ve 3 adım. Ayrıntılar `docs/` altında.
7. **Lisans** (#17): Kod MIT, harita verisi ODbL.

Son durum: `main` üzerinde 161 Python testi ve 4 ekran testi geçti. Yedi PR'ın hepsi CI yeşilken birleştirildi.

## Verdiğim kararlar

Tamamı gerekçesiyle [kararlar.md](kararlar.md) içinde. En önemlisi: **kalıcılık varsayılan olarak kapalı.** Docker ile açık gelir; elle çalıştırırken `CITYMIND_DB_PATH` vermen gerekir.

## Yarım kalanlar

- 3B harita görünümü: başlanmadı.
- Denenmeyenler: `train`, `compare`, `ring` (uzun koşular), `gui_snapshot`, Linux kurulumu ve README'deki `--endpoint` gönderim komutları (bu akışı otomatik testler sınıyor).
- CI Docker dosyalarını sınamıyor.
- API sözleşme dosyasına (`contracts/telemetry_schema.json`) 401 yanıtı eklenmedi.
- Tekrar oynatmada anomaliler gösterilmiyor.

## Kontrol etmen gerekenler

- **8000 portu:** Bilgisayarında AegisGraph bu portu kullanıyor. CityMind için önce onu kapat ya da PowerShell'de `$env:CITYMIND_PORT="8010"` yaz. Deneme 8010'da yapıldı.
- **İlk açılışta harita boştur.** Veri göndermek veya bitmiş koşu açmak gerekir.
- **Başka adresteki bir arayüz** backend'e bağlanacaksa `CITYMIND_CORS_ORIGINS` tanımlanmalı.
- **Lisans sahibi** olarak `kdemirwarehouse` yazdım; gerçek adını istiyorsan değiştir.
- **Docker Desktop'ı** deneme için ben açtım ve sonunda kapattım. Açılınca `n8n` kapsayıcın da kendiliğinden çalıştı; kapanınca o da durdu.
