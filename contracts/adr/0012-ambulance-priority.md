# ADR-0012 — Ambulansa yeşil öncelik

**Kabul edildi · 2026-12-25**

## Soru

Fırat Üniversitesi Hastanesi'ne giden bir ambulansa yeşil öncelik verilirse
varış süresi kısalır mı, diğer araçlar ne kadar etkilenir?

## İki durum

"Akıllı ışık" anahtarının iki konumu yalnızca ambulans önceliğiyle ayrılır:

- **Kapalı:** [ADR-0008](0008-signal-control-comparison.md)'deki sabit süreli
  program, değiştirilmeden.
- **Açık:** aynı program; ambulans yaklaşırken öncelik kuralı devreye girer.

Kuyruğa göre kural bu karşılaştırmaya katılmaz. Katılsaydı diğer araçlardaki
farkın ne kadarının öncelikten geldiği ayrılamazdı.

## Öncelik kuralı

Her simülasyon saniyesinde, ambulansın rotasında 200 m içindeki her araç
kavşağı ışığı için:

- Ambulansın bağlantısı yeşilse yeşil bitirilmez.
- Değilse, yanan yeşil en az 10 saniyesini doldurunca sıradaki faza geçilir.
- Sarı faz ağdaki süresiyle (6 s) aynen çalışır. Faz atlanmaz, sıra bozulmaz.

Ambulans geçince ışık kendi programına döner. Ambulans kırmızıda geçmez,
diğer araçlar yol açmaz (mavi ışık davranışı modellenmez). Yaya geçidi
ışıklarına (Y1–Y4) dokunulmaz. Araç kavşaklarında yaya fazı modellenmediği
için 10 s en az yeşil gerçek yaya süresi hesabının yerine geçmez.

## Ambulans

- Rota: OSM'deki Anadolu Hastanesi'ne en yakın sokaktan Fırat Üniversitesi
  Hastanesi'ne en yakın yola, SUMO'nun en kısa yolu. Hasta nakli **kurgudur**.
  Parça kimlikleri `simulator/sumo/ambulance.json` içindedir.
- 300. saniyede yola çıkar (trafik önce oluşsun).
- Hız sınırına uyar (`speedFactor` 1).

## Ölçüm düzeni

Sonuçlar görülmeden sabitlenmiştir:

- ADR-0008 ile aynı ağ, talep (`arterial`, sentetik) ve 900 s süre.
- Dört talep profili, tohumlar 1-10; her tohum iki durumda da aynı rota
  dosyasını kullanır.
- Ölçütler: ambulansın varış süresi ve beklemesi; diğer araçların ortalama
  beklemesi, ağdaki ortalama duran araç ve varan araç.
- Ortalamanın yanında kaç tohumda daha iyi, kaçında daha kötü olduğu yazılır.
- 200 m ve 10 s ayarlanmadan kullanılır. Sonuç kötüyse olduğu gibi yazılır.
- Ekranda oynatılan kayıt `morning` profili, tohum 1'dir.

## Ek: kalkış anı taraması (ilk sonuçtan sonra eklendi)

Sabit süreli programda ambulans her tohumda aynı anda çıkınca ışıklara hep
benzer fazda varır; tohumlar bunu değiştirmez. Bu yüzden ikinci bir ölçümde
kalkış `300 + 9 × (tohum − 1)` saniyedir; 10 tohum 90 saniyelik döngüyü
örnekler. Ana ölçüm ve kural değişmedi; iki sonuç birlikte yazılır.

Taramada `evening`, tohum 9'da ambulans iki durumda da bir kavşağın içinde
kilitlendi (SUMO kavşak modeli, bkz. [ADR-0010](0010-campus-ring-line.md)).
Motor ayarı sonuç görüldükten sonra değiştirilmedi; o tohum ambulans
ortalamalarına iki durumda da girmez ve tabloda belirtilir.

## Sınırlar

Talep sentetiktir, faz süreleri gerçek değildir, ışıklar sahada
doğrulanmamıştır. Tek rota ölçülür.
