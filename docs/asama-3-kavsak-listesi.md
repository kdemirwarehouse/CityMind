# Aşama 3 · Kontrol edilecek ışık listesi

**Durum: masa başında kontrol edildi (24 Aralık 2026).** Kaynak, `build/firat-v2/` SUMO ağı ve aynı OSM
kesitidir. **Sahada doğrulanmadı. Gerçek faz süreleri elimizde yok.**
SUMO'daki süreler `netconvert` tarafından üretilmiştir.

![Işık konumları](images/harita.png)

© OpenStreetMap contributors.

## Araç ışıkları

SUMO'daki her ışık iki giriş yolunu sırayla geçirir: 39 s yeşil, 6 s sarı,
39 s yeşil, 6 s sarı. Toplam döngü 90 saniyedir.

| Grup (olası tek kavşak) | No | Sokak adı (OSM) | `sumo-gui` arama kimliği | Konum (enlem, boylam) |
| --- | --- | --- | --- | --- |
| **A** (yaklaşık 40 m) | K1 | Prof. Dr. Necmettin Erbakan Bulvarı | `signal_3807169316` | 38.679885, 39.206936 |
| | K2 | Yunus Emre Bulvarı | `signal_1131168473` | 38.679813, 39.207244 |
| | K3 | Yahya Kemal Caddesi | `signal_3807169315` | 38.679593, 39.207199 |
| **B** (yaklaşık 80 m) | K4 | adsız | `signal_4360031770` | 38.671834, 39.189956 |
| | K5 | adsız | `signal_6583702190` | 38.671791, 39.190389 |
| | K6 | Atatürk Bulvarı | `signal_6581323106` | 38.671508, 39.190574 |
| | K7 | Malatya Caddesi | `signal_4364549740` | 38.671273, 39.189789 |
| **C** (yaklaşık 65 m) | K8 | Beyzade Efendi Bulvarı | `signal_4364549705` | 38.666427, 39.177324 |
| | K9 | Malatya Caddesi, İmam Efendi Bulvarı | `signal_4364549706` | 38.666099, 39.177936 |
| | K10 | Malatya Caddesi, İmam Efendi Bulvarı | `signal_4364549707` | 38.665957, 39.177476 |

## Yaya geçidi ışıkları

Elazığ–Keban yolu üzerinde dört nokta (Y1–Y4, yaklaşık 38.6727, 39.1816):
`12928069146`, `12928069144`, `12928069147`, `12928069145`. SUMO'da 79 s
yeşil, 6 s sarı, 5 s kırmızıdır. **Öneri: karşılaştırmada bunlara dokunulmaz.**

## Kontrol sonucu

Kullanıcının isteğiyle kontrol, OSM etiketleri ve ağ geometrisi üzerinden
yapıldı. **Saha veya uydu görüntüsü kontrolü yapılmadı.**

- **A ve B ışıklı dönel kavşaktır.** İçteki yollar OSM'de
  `junction=roundabout` etiketlidir (`34256632`, `375886273`). K1–K3 ve K4–K7
  bunların giriş ışıklarıdır.
- **C** bölünmüş yolların kesiştiği tek bir kavşak yapısıdır; K8–K10 onun
  parçalarıdır.
- Her ışık OSM'de `highway=traffic_signals` kaydına dayanır. Kaydın sahada
  hâlâ geçerli olduğu veya listede eksik ışık bulunmadığı doğrulanamadı.

Bu nedenle her K ışığı kendi girişlerinin kuyruğuna göre ayrı yönetilir.

`sumo-gui` ile bakmak isterseniz:

```powershell
.\.venv\Scripts\sumo-gui.exe -n build\firat-v2\map.net.xml
```

"Locate" menüsünden kavşak aramayı açıp yukarıdaki kimliği yazın.
