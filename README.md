# Ucuz Mobil Surum

Migros Yemek, Trendyol GO, Getir Yemek, Yemeksepeti ve Tıkla Gelsin
uzerinde yemek/urun fiyatlarini karsilastiran bir sistem. Python cekirdek +
FastAPI backend + Flutter istemci.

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

Proje, bes platformun **resmi olarak belgelenmemis, tuketici uygulamalarinin
kullandigi ic uc noktalarini** cagirir:

| Platform | Yontem |
|---|---|
| Migros | `migros.com.tr/rest/food-bff/...` dahili REST |
| Trendyol GO | `api.tgoapis.com/...` dahili REST |
| Getir | `food-client-api-gateway.getirapi.com/...` dahili REST |
| Yemeksepeti | sitemap + `tr.fd-api.com` vendor API, **Playwright** (stealth yok) |
| Tıkla Gelsin | sitemap + `api.tiklagelsin.com` REST, **istisna: asagiya bakin** |

Resmi satici/partner API anahtari kullanilmaz. Dort platform icin ozel
`authorization`, `x-agent` veya cihaz imzasi basligi da eklenmez. Bu kural
yeni provider'lar icin **varsayilan** olarak gecerlidir.

**Tıkla Gelsin — bilincli tek istisna (2026-08-16):** Bu platformun veri
API'si `Authorization: Bearer <token>` ve bir `deviceUniqueId` gerektiriyor.
Token, `POST /tg/user/api/v1/auth/generate-public-token` ile **kimlik
dogrulamasiz** aliniyor; JWT payload'inda yalnizca verilen cihaz kimligi ve
son kullanma tarihi var, kullanici/hesap/satici bilgisi yok — yani gizli
bir satici/partner anahtari degil, anonim bir oturum jetonu. Yine de bu,
yukaridaki "ozel authorization basligi eklenmez" kuralinin **birebir
karsiligi**; kural bu tek platform icin bilerek gevsetildi. Tam gerekce,
dogrulama adimlari ve alternatiflerin degerlendirmesi:
`arastirma_tiklagelsin.md` (yerel, depoya dahil degil — bkz. `.gitignore`).

**Bu, hicbir platform icin "tamamen kamuya acik akislar" demek degildir:**

- Cagrilan uc noktalar belgelenmis kamu API'leri degil, uygulamalarin ic
  cagrilaridir.
- Yemeksepeti otomatik erisimi teknik olarak bloklayabiliyor. Proje bunu
  asmaya calismaz: `playwright-stealth` bilincli olarak kullanilmiyor
  (2026-08-15'te kaldirildi). Site bloklarsa provider o platform icin
  bos sonuc doner ve konsola aciklayici bir uyari basar; program cokmez,
  ama sessizce de gecistirmez.

### Platformlarin kullanim kosullari

Bes platformun kosullari incelendi. Ozet (hukuki tavsiye degil, metinlerin
olgusal ozeti; tarih 2026-08-15/16):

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
- **Tıkla Gelsin** — genel bir "Kullanim Kosullari" belgesi yayimlanmamis.
  Bulunan tek sozlesmesel belge bir **uyelik** sozlesmesi ("Tıkla Gelsin
  Üyelik Kullanıcı Sözleşmesi") ve "Ata Express tarafından belirlenen
  şekil dışında ve/veya yetkisiz şekilde ulaşmamayı" ve "izin almadan
  ...ticari veya reklam amacıyla kullanmamayı" iceriyor. Kapsami tartismali:
  metin kayitli **uyeleri** bagliyor gibi okunuyor, bu provider ise uye
  olmuyor. `robots.txt` (`api.tiklagelsin.com`) `*` icin `Allow: /` diyor,
  engel degil. Detay: `arastirma_tiklagelsin.md`.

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
- Gizli/ayricalikli kimlik dogrulama basliklari **varsayilan olarak**
  eklenmez. Tıkla Gelsin bilincli tek istisna (yukariya bakin); yeni bir
  istisna gerekiyorsa ayni acikliktaki gerekce burada belgelenmeli, sessizce
  eklenmemeli.
- Hedef platformun `robots.txt` ve kullanim kosullari once okunmalidir;
  bulgular `arastirma_*.md` olarak yerel tutulur.
- Fetch hatalari `get_last_<platform>_status()` deseniyle disariya
  yansitilmali (bkz. `providers/migros_provider.py`), sessizce yutulmamali.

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
