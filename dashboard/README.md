# Harita ekranı (`dashboard/`)

Leaflet ve düz HTML/JavaScript. Derleme adımı yoktur; FastAPI `/dashboard/`
yolunda sunar. Kullandığı uçlar
[ADR-0007](../contracts/adr/0007-map-dashboard-api.md) içindedir. Leaflet ve
harita altlığı internetten yüklenir.

## Çalıştırma

Depo kökünde, `build/firat-v2/` ağı hazırken:

```sh
python -m simulator.sumo.geojson
python -m uvicorn backend.main:app --port 8000
```

İkinci terminalde koşuyu başlatın ve <http://localhost:8000/dashboard/>
adresini açın. `--pace 2`, her 10 simülasyon saniyesinden sonra 2 saniye bekler.

```sh
python -m simulator.sumo.run --output build/dashboard-run --pace 2 --endpoint http://localhost:8000/api/v1/telemetry/batch
```

Her koşu için yeni veya boş bir `--output` dizini seçin. Yeni koşudan önce
backend'i yeniden başlatın: koşular aynı simülasyon saatini kullandığından eski
ölçümler yenileriyle karışır.

## Tekrar oynatma

Bitmiş bir koşuyu izlemek için "Bitmiş koşuyu aç" ile çıktı dizinindeki
`telemetry.jsonl` dosyasını seçin; "Oynat/Durdur" ve zaman çubuğunu kullanın.
Dosya tarayıcıda okunur, sunucuya gönderilmez. Anomaliler gösterilmez; aracı
olmayan örnek anları olay üretmediği için zaman çubuğunda yer almaz.

## Testler

```sh
python -m pytest -q tests/test_map_api.py tests/test_dashboard.py
node --test tests/dashboard_logic.test.js
```

Harita verisi © OpenStreetMap contributors.
