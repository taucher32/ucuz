# Provider İzleme (Provider Watch) — Tasarım

Tarih: 2026-11-04
Durum: tasarım onaylandı, spec incelemesi bekliyor

## Problem

Beş provider platformların belgelenmemiş iç uç noktalarını çağırıyor. Bu
uç noktalar haber verilmeden değişiyor, engelleniyor veya kapanıyor, ve
şu an bunu ancak bir kullanıcı araması bozulduğunda fark ediyoruz.

2026-11-04 oturumunda aynı gün içinde beş ayrı bozulma bulundu; hiçbiri
önceden haber vermedi:

| Platform | Bozulma |
|---|---|
| Getir | 12 şehrin hepsinde HTTP 200 + `result.error: NoNearRestaurantAvailableForLocationError`, sessiz boş sonuç |
| Yemeksepeti | Site 403 ile bot doğrulaması dönüyor |
| Trendyol | Eşleşmeyen sorguda 55 sn timeout |
| Tıkla Gelsin | `www.tiklagelsin.com` DNS çözümü geçici olarak düştü |
| Migros | 3/510 menü boş gövde döndürüyor |

Provider'ların fetch hataları artık `get_last_<platform>_status()` ile
dışarı yansıyor, ama bu bilgi yalnızca bir arama sırasında ve yalnızca o
aramayı yapan kullanıcıya görünüyor. Uygulama boştayken kimse bakmıyor.

## Hedef

Backend çalışırken provider'ları periyodik olarak yoklayan, bozulmayı
**durum değiştiği anda** konsola ve diske raporlayan bir izleyici.

Oto-onarım yok: izleyici yalnızca tespit eder ve raporlar. Kod
değişikliğini kullanıcı veya bir Claude oturumu yapar.

## Kapsam dışı

- Provider kodunu otomatik yeniden yazma / yama uygulama.
- Ham JSON alan sözleşmesi (`product.price` yolu vb. elle yazılmış liste).
  Bu oturumdaki hiçbir bozulma alan adı değişimi değildi; liste her
  provider güncellemesinde elle bakım isterdi. Yerine normalize çıktı
  kontrol edilir (aşağıda).
- Dışarı bildirim (Telegram, webhook, e-posta).
- `GET /provider-health` endpoint'i. Rapor dosyası yeterli; gerekirse
  sonra eklenir.
- Yoklama şehri yapılandırması. Sabit `istanbul`.

## Tasarım

### Bileşenler

```
provider_watch.py               izleyici: kanaryalar, değerlendirme, durum geçişi, rapor
tests/test_provider_watch.py    ağ kullanmayan testler
provider_health/                çıktı dizini (git'e girmez)
  last_report.json              her turda üzerine yazılır
  report-YYYYMMDD-HHMM.md       yalnızca durum değişen turlarda; son 20 tutulur
yemek_mobil/app.py              lifespan ile görev başlatma; "arama sürüyor" sayacı
```

### Kanarya

Her provider için, kendi arama fonksiyonu küçük bir sorguyla çalıştırılır:

| Provider | Çağrı | Not |
|---|---|---|
| migros | `get_city_list` → `search_dish_in_city_migros_parallel(id, 'pizza', 20)` | şehir listesi de yoklamanın parçası |
| trendyol | `get_trendyol_cities` → `find_trendyol_city_id` → `search_dish_in_city_trendyol(1, id, 'pizza', 20)` | |
| getir | `search_dish_in_city_getir('istanbul', 'pizza', 20)` | |
| tiklagelsin | `search_dish_in_city_tiklagelsin('istanbul', 'pizza', 15)` | koordinat dizinini de besler |
| yemeksepeti | `_fetch_all_vendors_async(_ISTANBUL_FALLBACK[:5], 'istanbul')` + `_apply_query_filter` | **`search_dish_in_city_yemeksepeti` çağrılmaz**, çünkü o, sonucu 2 saatlik `_vendor_cache`'e yazar ve gerçek aramaları küçük örnekle kirletir |

Kanarya sorgusu (`pizza`) ve `max_stores` değerleri `CANARY` sabitinde
durur. Sayılar yoklamayı ucuz tutmak için seçildi: tur başına yaklaşık 70
istek, günde ~300.

Kanarya bir worker thread'de, `PLATFORM_TIMEOUT_SECONDS[platform]`
süresiyle `asyncio.wait_for` altında çalışır. Provider'ların hepsinin
kendi iç bütçesi var (Trendyol 40 sn, Tıkla Gelsin 70 sn, Yemeksepeti
403'te hemen çıkış), timeout sonrası thread arka planda sürmez.

### Değerlendirme

Bir kanarya turu şu girdiyi üretir: `rows` (normalize sonuç listesi),
`status` (`get_last_*_status()` kopyası), `exc` (istisna/timeout veya
`None`), `seconds`. Saf bir `evaluate()` fonksiyonu tek durum döndürür:

| Durum | Koşul |
|---|---|
| `down` | `exc` var, **veya** `status['had_fetch_error']` ve `rows` boş |
| `degraded` | `rows` dolu ama satırların **%50'sinden fazlası** şema kontrolünü geçemiyor |
| `empty` | hata yok, `rows` boş |
| `ok` | diğer her durum |

Şema kontrolü, uygulamanın tükettiği normalize satırı doğrular:
`product_name` dolu `str`, `store_title` dolu `str`, `price` sayı ve
`> 0`, `price_unit ∈ {'major','minor'}`. Bir ham alan yeniden
adlandırılırsa fiyat 0 veya isim boş çıkar ve bu kontrol yakalar.

`had_fetch_error` ama `rows` dolu ise (ör. Migros'ta 3/510 boş menü) durum
`ok` kalır; ayrıntı rapordaki `notes` alanına yazılır, alarm üretmez.

`empty` tek turda alarm üretmez (küçük örnekte eşleşme olmayabilir). İki
tur art arda `empty` olursa `degraded`'a yükseltilir.

### Durum geçişi ve bildirim

İzleyici her provider'ın son durumunu bellekte tutar. Konsola yalnızca
şu iki durumda yazar:

1. **Durum değişti** (`ok → down`, `down → ok`, `ok → degraded` ...).
2. **İlk tur**: her provider'ın mevcut durumu bir kez raporlanır.
   Bu yüzden Getir ve Yemeksepeti bugünkü haliyle ilk turda `down`
   görünür; sonraki turlarda `down` kaldıkları sürece sessiz kalır.

Durum bellekte tutulur, diske değil: yeniden başlatma ilk tur kuralını
yeniden tetikler. Bilinçli basitlik.

Konsol biçimi:

```
[watch] KIRILDI getir: ok -> down (hata, 0 satir) restaurant_list_failures=6
[watch] DUZELDI trendyol: down -> ok (20 satir, 3.1s)
[watch] rapor: provider_health/report-20261104-1400.md
```

`last_report.json` her turda güncellenir (provider başına durum, satır
sayısı, süre, status sözlüğü, `notes`, `since`). Markdown rapor yalnızca
bir geçiş olan turda yazılır ve başlık satırında "bu raporu bir Claude
oturumuna yapıştırıp düzeltme isteyebilirsin" notunu taşır; ihlal eden
satırlardan ve istisnadan en fazla 3'er örnek içerir.

### Yaşam döngüsü ve yapılandırma

`yemek_mobil/app.py` içinde FastAPI `lifespan` ile bir asyncio görevi
başlatılır, kapanışta iptal edilir. Görev: 60 sn bekle → tur → aralık kadar
bekle → tur ...

| Ortam değişkeni | Varsayılan | Etki |
|---|---|---|
| `PROVIDER_WATCH` | açık | `0` ise görev hiç başlamaz |
| `PROVIDER_WATCH_INTERVAL_HOURS` | `6` | tur aralığı |

Bir tur providerları **sırayla** yoklar, paralel değil.

### Canlı aramayla çakışma

`_LAST_*_STATUS` sözlükleri modül düzeyinde global ve her arama başında
sıfırlanıyor. Kanarya, kullanıcı araması sürerken aynı provider'ı
çalıştırırsa birbirlerinin durumunu ezer.

Önlem: `/search` endpoint'i arama boyunca bir sayaç artırır
(`provider_watch.active_search()` bağlam yöneticisi). Tur başlarken ve her
provider'dan önce sayaç `> 0` ise izleyici 60 sn bekler. Tam kilit yok:
kanarya sürerken başlayan bir kullanıcı aramasında çakışma hâlâ mümkün
(canlıda nadir, kanarya yaklaşık 10–60 sn sürüyor). Koda `ponytail:` notu
düşülür; kalıcı çözüm status'u çağrı bağlamına taşımak olur.

## Hata yönetimi

- Bir kanaryadaki beklenmedik istisna o provider'ı `down` yapar, turu
  ve görevi öldürmez.
- Rapor dizini yazılamazsa konsola uyarı basılır, izleme sürer.
- `PROVIDER_WATCH` kapalıysa modülün hiçbir yan etkisi olmaz.

## Test

Hepsi ağ ve Playwright kullanmaz, stdlib `unittest`:

1. `evaluate()` tablo testi: `down` (istisna; hata+boş), `degraded`
   (>%50 şema ihlali), `empty`, `ok`, hata+dolu → `ok` + `notes`.
2. Şema kontrolü: boş isim, `price=0`, geçersiz `price_unit`.
3. Durum geçişi: ilk tur raporlar; aynı durum sessiz; geçiş bir kez
   raporlanır; art arda iki `empty` → `degraded`.
4. Bir tur, sahte kanaryalarla: istisna atan kanarya diğerlerini
   engellemez; `last_report.json` doğru yazılır; geçiş yoksa markdown
   dosyası oluşmaz; rotasyon son 20'yi tutar.
5. Meşgul sayacı: `active_search()` içindeyken tur ertelenir.
6. `PROVIDER_WATCH=0` iken `lifespan` görev başlatmaz.
7. Yemeksepeti kanaryası `_vendor_cache`'e yazmaz.

## Bilinen sınırlar

- Rapor "hangi ham alan kayboldu"yu söylemez, yalnızca "Trendyol: 20
  satırın 20'sinde price=0" gibi sonucu söyler. Teşhis kullanıcıda veya
  bir Claude oturumunda.
- Küçük örnek: Migros/Trendyol'da `pizza` ile 20 mağazada eşleşme
  olmayabilir; bu yüzden `empty` iki tur toleranslı.
- Yemeksepeti kanaryası sitemap adımını atlar; yalnızca vendor API
  erişimini ve bot engelini yoklar.
- Çakışma önlemi kısmi (yukarıda).
- Bilgisayar uykudayken tur çalışmaz; uyanınca aralık yeniden başlar.
- Yeni provider eklenince `CANARY`'ya satır eklemek gerekir; README'deki
  "Yeni provider eklerken" listesine bu madde eklenir.
- `docs/superpowers/specs/2026-10-28-konum-bazli-arama-design.md`
  `SearchRequest`/`build_payload` imzasını değiştirebilir. İzleyici
  `build_payload`'u değil provider fonksiyonlarını doğrudan çağırdığı
  için etkilenmez; yalnızca `/search` içindeki sayaç sarmalayıcısı aynı
  endpoint'e dokunur.
