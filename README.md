# efatura-denetim

UBL-TR e-fatura ve e-arşiv faturalarındaki hesap hatalarını, yanlış kimlik numaralarını ve mükerrer
kayıtları bulan araç. Komut satırında ya da kurulum istemeden tarayıcıda çalışır.

**[prettyinmylife.github.io/efatura-denetim](https://prettyinmylife.github.io/efatura-denetim/)** ·
[örnek faturalarla aç](https://prettyinmylife.github.io/efatura-denetim/#ornek)

![Tarayıcı sayfasında örnek faturaların denetim sonucu](docs/ekran.png)

GİB'in şematron kuralları faturanın biçimine bakar: alan var mı, kod listede mi. Rakamların birbirini
tutup tutmadığına bakmaz. Miktar × fiyatı yanlış, ödenecek tutarında iki rakamı yer değiştirmiş bir fatura
şematrondan geçebilir. Bu araç o tarafı denetler.

```
$ efatura-denetim ornekler --kdv
ORN2026000000002  ornekler/yanlis-tutar.xml
  HATA   SATIR_TUTARI    2. satır (Kalem 2): 720,00 olmalı, 270,00 yazılmış
  HATA   ODENECEK_TUTAR  1.548,00 olmalı, 1.584,00 yazılmış

ORN2026000000003  ornekler/yanlis-vkn.xml
  HATA   KIMLIK_NO       alıcı VKN 7750409397 kontrol hanesini tutmuyor

ORN2026000000001  ornekler/kopya.xml
  HATA   MUKERRER        aynı ETTN daha önce geçti: ornekler/dogru.xml

Ay          KDV         Matrah (TL)        Vergi (TL)
2026-03     %20            1.590,00            318,00

4 fatura okundu, 3 tanesinde 4 hata, 0 uyarı var.
```

## Tarayıcıda

Sayfa komut satırındaki Python kodunun aynısını [Pyodide](https://pyodide.org) ile tarayıcının içinde
çalıştırır; kurallar ikinci kez yazılmadı. İlk açılışta yaklaşık 6 MB iner.

Faturalar bilgisayardan çıkmaz. Sayfanın içerik güvenlik politikası (CSP) kendi adresi dışına bağlantı kurmasına
izin vermez; Pyodide ve yazı tipi de bu yüzden dışarıdan değil, aynı adresten gelir.

## Kurulum

Python 3.11 veya üstü gerekir.

```
pip install git+https://github.com/Prettyinmylife/efatura-denetim
```

## Kullanım

```
efatura-denetim fatura.xml                 tek dosya
efatura-denetim mart/ nisan.zip            klasörler ve ZIP arşivleri, alt klasörlerle birlikte
efatura-denetim mart/ --csv bulgular.csv   bulguları Excel'de açılacak biçimde kaydet
efatura-denetim mart/ --json rapor.json    sonucu başka bir programa aktarmak için kaydet
efatura-denetim mart/ --kdv                oranlara göre aylık KDV toplamı
```

Çıkış kodu hata yoksa 0, hata ya da okunamayan dosya varsa 1, denetlenecek fatura yoksa 2.
Araç hiçbir yere bağlanmaz.

## Neleri denetler

| Kural | Baktığı şey |
| --- | --- |
| `SATIR_TUTARI` | miktar × birim fiyat − iskonto + masraf |
| `SATIR_TOPLAMI`, `VERGISIZ_TUTAR` | satırların toplamı, belge iskontosu ve masrafı |
| `VERGI_TUTARI`, `VERGI_TOPLAMI` | matrah × oran, vergi kalemlerinin toplamı |
| `VERGILI_TUTAR`, `ODENECEK_TUTAR` | vergiler dahil tutar, tevkifat ve yuvarlama |
| `KIMLIK_NO` | VKN ve TCKN kontrol haneleri |
| `FATURA_NO`, `ETTN`, `TARIH` | biçim, numaradaki yıl, ileri tarih |
| `ISTISNA`, `TEVKIFAT`, `KUR` | sıfır KDV'nin sebebi, tevkifat bilgisi, dövizli faturanın kuru |
| `SATIR_SAYISI` | bildirilen ve gerçek satır sayısı |
| `MUKERRER` | aynı ETTN ya da aynı satıcıdan aynı numara |

## Resmî örneklerle sonuç

Araç, GİB'in yayımladığı iki paketteki (UBL-TR 1.2.1 ve e-Fatura paketi) 43 fatura dosyasıyla denendi.
Dört örneğin tutarları gerçekten birbirini tutmuyor; örneğin `ISTISNA-2.xml` 8 × 31.750 için 254.000 yerine
264.000 yazıyor. Örneklerdeki VKN'lerin çoğu uydurma olduğu için `KIMLIK_NO` neredeyse hepsinde çıkıyor.

Asıl zorluk, doğru faturaya hata dememek. Bazı satıcılar mal/hizmet toplamını iskontodan
önce, bazıları sonra yazıyor; tevkifatlı faturada vergi toplamı brüt de net de olabiliyor. İki yazım da kabul
ediliyor. `tests/test_rules.py` içindeki `CORRECT` listesi bu durumları tutar.

## Sınırlar

- İmzayı ve şematronu denetlemez; onun yerine değil, yanında kullanılır.
- Özel matrahlı faturalarda ve gelir/kurumlar vergisi stopajı olanlarda vergiler dahil ve ödenecek tutarı
  denetlemez.
- Her kalem için bir kuruş yuvarlama farkını kabul eder.
- KDV özeti beyanname değildir; tevkifatı ve istisnaları ayırmaz.

## Geliştirme

```
uv sync
uv run pytest
uv run ruff check .
```

Tarayıcı sayfası `web/` klasöründedir, Node gerekir:

```
cd web
npm ci
npm start          http://127.0.0.1:5201
npm test           sayfanın kullandığı motoru örnek faturalarla dener
```

## Lisans

MIT
