# Kararlar (2026-12-25 gece çalışması)

- **Sağlık kontrolü:** Temiz sanal ortamda 150 Python ve 3 Node testi geçti; denenen README komutları çalıştı, kod düzeltmesi gerekmedi. Uzun koşular (`train`, `compare`, `ring`) 10 dakika sınırı nedeniyle denenmedi.
- **SQLite isteğe bağlı (`CITYMIND_DB_PATH`):** Varsayılan açık olsaydı aynı simülasyon saatini kullanan eski ve yeni koşular haritada karışırdı. Gerekçe ve ayrıntı [ADR-0011](../contracts/adr/0011-sqlite-persistence.md) içinde.
- **API anahtarı:** Yalnızca `POST` uçları korunur ve yalnız `CITYMIND_API_KEY` tanımlıysa; okuma uçları açık kalır ki harita ekranı ayarsız çalışsın. Anahtar `X-API-Key` başlığında sabit süreli karşılaştırılır.
- **CORS:** Varsayılan `*` yerine her porttaki `localhost`, `127.0.0.1` ve `[::1]`; başka adres gerekiyorsa `CITYMIND_CORS_ORIGINS` ile verilir.
- **Tekrar oynatma:** Koşunun `telemetry.jsonl` dosyası tarayıcıda okunur; yeni API ucu gerekmez ve bellek sınırından etkilenmez. Karşılığında anomaliler oynatmada gösterilmez.
- **Docker:** Yol dosyası depoda olmadığı için compose içinde tek seferlik `prepare` servisi onu üretir; backend imajı SUMO içermez. Port yalnız `127.0.0.1`e açılır. 2026-12-25 01:39da Windows Docker Desktop üzerinde temiz bir kopyadan 8010 portunda denendi (8000 doluydu): harita ve yollar 200 döndü, kayıt yeniden başlatmadan sonra korundu.
- **Lisans:** Kod MIT; telif sahibi commit kimliği `kdemirwarehouse`. ODbL notu, lisans dosyasının standart kalması için ayrı `NOTICE.md` içinde.
- **README düzeni:** Sonuçlar `docs/sonuclar.md`, mimari ve komutlar `docs/kullanim.md` içine taşındı; rapor betikleri tabloları artık `docs/sonuclar.md` dosyasına yazar.
