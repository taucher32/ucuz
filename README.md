# Ucuz Mobil Surum

Migros Yemek, Trendyol GO, Getir Yemek ve Yemeksepeti uzerinde yemek/urun
fiyatlarini karsilastiran bir sistem. Python cekirdek + FastAPI backend +
Flutter istemci.

> **Kapsam:** Bu proje platformlarin belgelenmemis ic uc noktalarini cagirir
> ve en az iki platformun kullanim kosullariyla celisir. Kisisel kullanim,
> ogrenme ve teknik referans amaclidir; ticari kullanim icin uygun degildir.
> Ayrinti: [Bu Proje Ne Yapiyor — ve Sinirlari](#bu-proje-ne-yapiyor--ve-sinirlari)

Bu klasor, `yemek_programi` icin bagimsiz mobil surum paketidir.

Icerik:

- `yemek_mobil_flutter/`: Flutter mobil uygulama
- `yemek_mobil/`: FastAPI mobil backend
- `providers/`, `yemek2.py`, `config.py`, `utils.py`: backendin kullandigi cekirdek scraping kodlari

Calistirma:

1. Backend bagimliliklarini yukleyin:

```powershell
pip install -r requirements.txt
playwright install chromium   # sadece Yemeksepeti icin
```

2. Backend'i baslatin:

```powershell
uvicorn yemek_mobil.app:app --host 0.0.0.0 --port 8000
```

3. Flutter uygulamasini calistirin:

```powershell
cd yemek_mobil_flutter
flutter pub get
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

Supabase kullanacaksaniz ek olarak `SUPABASE_URL` ve `SUPABASE_ANON_KEY` de verin.

## Testler

Birim testler stdlib `unittest` ile yazildi, ek bagimlilik gerekmez:

```powershell
python -m unittest discover -s tests -t .
```

Ag erisimi gerektirmezler; normalize/fiyat/siralama mantigini ve API
sozlesmesini kontrol ederler.

## Bu Proje Ne Yapiyor — ve Sinirlari

Bu bolum bilerek acik yazildi. Onceki hali projenin gercekte yaptigini tam
yansitmiyordu.

### Yontem

Proje, dort platformun **resmi olarak belgelenmemis, tuketici uygulamalarinin
kullandigi ic uc noktalarini** cagirir:

| Platform | Yontem |
|---|---|
| Migros | `migros.com.tr/rest/food-bff/...` dahili REST |
| Trendyol GO | `api.tgoapis.com/...` dahili REST |
| Getir | `food-client-api-gateway.getirapi.com/...` dahili REST |
| Yemeksepeti | sitemap + `tr.fd-api.com` vendor API, **Playwright** (stealth yok) |

Resmi satici/partner API anahtari kullanilmaz; ozel `authorization`, `x-agent`
veya cihaz imzasi basliklari eklenmez. Bu kural korunuyor ve yeni provider'lar
icin de gecerlidir.

**Ancak bu, "tamamen kamuya acik akislar" demek degildir:**

- Cagrilan uc noktalar belgelenmis kamu API'leri degil, uygulamalarin ic
  cagrilaridir.
- Yemeksepeti otomatik erisimi teknik olarak bloklayabiliyor. Proje bunu
  asmaya calismaz: `playwright-stealth` bilincli olarak kullanilmiyor
  (2026-08-15'te kaldirildi). Site bloklarsa provider o platform icin
  bos sonuc doner ve konsola aciklayici bir uyari basar; program cokmez,
  ama sessizce de gecistirmez.

### Platformlarin kullanim kosullari

Dort platformun kosullari incelendi. Ozet (hukuki tavsiye degil, metinlerin
olgusal ozeti; tarih 2026-08-15):

- **Migros** — en kisitlayici. Kullanim Kosullari `"deep-link"`,
  `"page-scrape"`, `"robot"`, `"spider"` ve "diger otomatik cihaz, program,
  algoritma veya metodoloji" kullanimini acikca yasakliyor; icerigin
  yalnizca "sahsi, ticari olmayan" amacla kullanilabilecegini soyluyor.
- **Getir** — veri tabani, katalog ve listelerin cogaltilmasini,
  kopyalanmasini ve dagitilmasini yasakliyor; hizmetlerin ticari amacla
  kullanilmasini da yasakliyor (md. 7.3).
- **Trendyol** — acik robot/scrape yasagi bulunamadi; jenerik telif maddesi
  var. Provider'in cagirdigi Trendyol GO icin ayri bir sozlesme bulunamadi.
- **Yemeksepeti** — kosul metnine erisilemedi (otomatik erisim bloklu).

Yani **bu projenin yaptigi is, en az iki platformun kullanim kosullariyla
celisiyor.** Bunu bilerek belirtiyoruz.

### Amaclanan kullanim

Bu depo **kisisel kullanim, ogrenme ve teknik referans** amaciyla
paylasilmistir. Ticari kullanim icin uygun degildir; yukaridaki kosullar
ticari kullanimi ayrica yasakliyor.

Kullanmayi dusunuyorsaniz:

- Sorumluluk kullanicidadir. Platformlarin kosullarini kendiniz okuyun.
- Istek hizini dusuk tutun; `config.py` icindeki timeout/retry ayarlarini
  agresiflestirmeyin.
- Elde edilen veriyi yeniden yayinlamayin veya bir urune donusturmeyin.
- Bir platform kaldirilmasini isterse ilgili provider silinecektir.

### Yeni provider eklerken

- Sonuc semasina `'price_unit': 'major'` veya `'minor'` mutlaka konmalidir
  (bkz. `yemek2._normalize_price_value` uyarisi).
- Gizli/ayricalikli kimlik dogrulama basliklari eklenmez.
- Hedef platformun `robots.txt` ve kullanim kosullari once okunmalidir;
  bulgular `arastirma_*.md` olarak yerel tutulur.

## HTTP Debug

- Backend HTTP loglarini acmak icin:

```powershell
$env:HTTP_DEBUG='1'
uvicorn yemek_mobil.app:app --host 0.0.0.0 --port 8000
```

- Flutter istemci loglarini acmak icin:

```powershell
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000 --dart-define=LOG_HTTP=true
```

- Her aramayi ham/normalize sonucuyla diske yazmak icin API isteginde `log_json=true` kullanilabilir. Kayitlar `search_logs/` altina yazilir.

Not:

- Diger klasorleri silseniz bile `ucuz` altindaki bu kopya mobil surum icin yeterlidir.
- Bu islem mevcut klasorleri silmez veya degistirmez.
