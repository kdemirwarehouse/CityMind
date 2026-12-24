# Kararlar (2026-12-25 gece çalışması)

- **Sağlık kontrolü:** Temiz sanal ortamda 150 Python ve 3 Node testi geçti; denenen README komutları çalıştı, kod düzeltmesi gerekmedi. Uzun koşular (`train`, `compare`, `ring`) 10 dakika sınırı nedeniyle denenmedi.
- **SQLite isteğe bağlı (`CITYMIND_DB_PATH`):** Varsayılan açık olsaydı aynı simülasyon saatini kullanan eski ve yeni koşular haritada karışırdı. Gerekçe ve ayrıntı [ADR-0011](../contracts/adr/0011-sqlite-persistence.md) içinde.
