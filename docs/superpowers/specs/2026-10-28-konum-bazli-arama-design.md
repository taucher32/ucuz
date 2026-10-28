# Konum Bazlı Arama — Tasarım

Tarih: 2026-10-28
Durum: onay bekliyor

## Problem

Arama şu an yalnızca şehir adı alıyor ve sonuçları yalnızca fiyata göre
sıralıyor. Kullanıcının nerede olduğu hiç bilinmiyor.

- `SearchRequest` tek konum girdisi olarak `city: str` alıyor
  (`yemek_mobil/models.py:9`).
- `sort_results` seçenekleri `price | price_desc | store | name`
  (`yemek2.py:263`). Mesafe seçeneği yok, varsayılan `price`.
- Sonuç satırlarında mesafe alanı hiç yok.
- Konum yalnızca *hangi mağazaların çekileceğine* karar vermek için, sabit
  şehir merkezi koordinatıyla kullanılıyor (`config.py` `CITY_COORDS`).

Sonuç: Beşiktaş'taki kullanıcıya "İstanbul" aramasında Pendik'teki mağaza
5 TL ucuzsa en üstte gösteriliyor. O mağazanın kullanıcıya teslimat yapıp
yapamayacağı hiç kontrol edilmiyor.

## Hedef

Kullanıcının koordinatını alıp, belirli bir yarıçap içindeki mağazalar
arasından en ucuzu çıkarmak.

Sıralama mantığı: **yarıçap filtresi + mevcut fiyat sıralaması**. Mesafeye
göre sıralama veya fiyat/mesafe karma skoru yok.

## Kapsam dışı

- Mesafeye göre sıralama seçeneği (`sort_by='distance'`).
- Adres metni → koordinat çevirimi (geocoding). İstemci koordinat yolluyor.
- İlçe/semt seçim listesi ve ~1000 ilçelik koordinat tablosu.
- Migros için adres bazlı teslimat akışı (aşağıda "Migros" bölümüne bakın).

## Doğrulanmış API bulguları

Tasarım, 2026-10-28'de canlı API'lere yapılan sorgulara dayanıyor:

| Platform | Koordinat girdisi | Mesafe verisi |
|---|---|---|
| Getir | Zaten `lat`/`lon` alıyor | Her restoranda `distance` alanı geliyor |
| Trendyol | Zaten `lat`/`lng` alıyor | `location.distance` (km) geliyor |
| Tıkla Gelsin | Şehir merkezi + 60 km haversine | Mağaza detayında `latitude`/`longitude` var |
| Yemeksepeti | Yalnızca şehir slug'ı | Doğrulanamadı — site otomatik erişimi blokladı (aşağıya bakın) |
| Migros | Yalnızca şehir ID | Hiçbir yerde koordinat yok |

Getir ve Trendyol'daki mesafe alanı, **API'ye gönderilen noktaya göre**
hesaplanıyor. Yani gerçek kullanıcı koordinatını gönderdiğimiz anda doğru
mesafe hesap yapmadan geliyor.

Migros için denenen ve başarısız olan yol: `search/stores` endpoint'ine
`latitude`/`longitude`, `lat`/`lon` ve `coordinate` gövde alanları ayrı ayrı
gönderildi. Üçü de 422 döndü; `cityIds` ile birlikte gönderildiğinde istek
geçti ama koordinat yok sayıldı (sonuçlar değişmedi). Mağaza listesinde ve
mağaza menüsünde koordinat alanı yok — yalnızca
`storeDTO.isSelectedAddressDeliverable` bayrağı var, bu da ayrı bir adres
kaydetme akışı gerektiriyor.

## Sözleşme

### İstek

`yemek_mobil/models.py` içindeki `SearchRequest`'e üç opsiyonel alan:

```python
lat: float | None = None
lng: float | None = None
radius_km: float = 10.0
```

CLI karşılıkları: `--lat`, `--lng`, `--radius`.

`lat`/`lng` gelmezse davranış bugünküyle birebir aynı kalır: şehir merkezi
koordinatı kullanılır, yarıçap filtresi hiç uygulanmaz. Mevcut istemciler ve
mevcut CLI çağrıları kırılmaz.

### Sonuç

Her sonuç satırına bir alan ekleniyor:

```python
distance_km: float | None
```

`None` değeri "mesafe bilinmiyor" demek ve **filtreden muaf** anlamına gelir.
Mesafesi bilinmeyen sonuç atılmıyor; fiyat sırasında listede kalıyor ve
"mesafe bilinmiyor" olarak işaretleniyor.

## Origin çözümleme

`utils.py` içine tek fonksiyon:

```python
def resolve_search_origin(city, lat=None, lng=None):
    """Kullanici koordinati varsa onu, yoksa sehir merkezini doner.

    -> {'lat': float, 'lng': float, 'is_user': bool}
    """
```

"Koordinat yoksa eski davranışa düş" kuralı burada bir kez yazılıyor. Beş
provider'da tekrar etmiyor. `is_user` bayrağı, provider'ların kullanıcı
koordinatı mı şehir merkezi mi aldığını bilmesini sağlıyor — Getir'in
çoklu-nokta taraması buna bakıp kendini kapatıyor.

## Provider değişiklikleri

Her `search_dish_in_city_*` fonksiyonu opsiyonel `origin` ve `radius_km`
parametresi alıyor.

### Getir (`providers/getir_provider.py`)

- `_candidate_coords` yerine `origin` kullanılıyor. `origin['is_user']`
  doğruysa İstanbul/Ankara/İzmir için tanımlı çoklu sabit nokta taraması
  atlanıyor — kullanıcı tek noktada, birden fazla nokta taramak gereksiz
  istek demek.
- `distance_km = restaurant['distance']`.

### Trendyol (`providers/trendyol_provider.py`)

- `_candidate_coords_for_city` yerine `origin`.
- `distance_km = restaurant['location']['distance']`.

### Tıkla Gelsin (`providers/tiklagelsin_provider.py`)

- `city_coords` yerine `origin`.
- Sabit `_STORE_RADIUS_KM = 60` kaldırılıyor, yerine `radius_km` parametresi.
- `distance_km`, mevcut `_haversine_km` ile hesaplanıyor.
- Ayrıca koordinat indeksi gerekiyor — aşağıdaki bölüme bakın.

### Yemeksepeti (`providers/yemeksepeti_provider.py`)

Vendor API yanıtında `latitude`/`longitude` alanı:

- **Varsa**: `_parse_vendor_to_record` bunları record'a yazıyor,
  `_apply_query_filter` haversine ile `distance_km` hesaplıyor.
- **Yoksa**: `distance_km = None` — Migros gibi filtreden muaf.

Hangisi olduğu implementasyonun ilk adımında doğrulanıyor. Tasarım aşamasında
doğrulanamadı: vendor API `perseus` header'ı istediği için düz `requests` ile
sorgulanamıyor (400 "perseus headers are absent"), Playwright üzerinden
yapılan iki deneme de hiç vendor yanıtı almadı — site otomatik erişimi
blokluyor (README "Bu Proje Ne Yapiyor - ve Sinirlari"). İki durumda da
davranış tanımlı olduğu için bu tasarımı bloklamıyor.

### Migros (`providers/migros_provider.py`)

Dokunulmuyor. Her sonuç `distance_km = None` ile dönüyor, yani şehir geneli
kalıyor ve filtreden muaf oluyor.

Gerekçe: Migros'ta koordinat bazlı mağaza arama mevcut endpoint'lerle mümkün
değil (yukarıdaki bulgulara bakın). Migros'u konum aramasında tamamen
atlamak, bir platformun tüm fırsatlarını kaybetmek ve arama sonucunu ciddi
zayıflatmak olurdu.

## Tıkla Gelsin koordinat indeksi

### Sorun

Tıkla Gelsin şu an sitemap'ten gelen ~3839 mağazayı rastgele karıştırıp
`max_stores` kadarını alıyor, sonra her birinin detayını çekip 60 km
filtresini uyguluyor (`providers/tiklagelsin_provider.py:318`).

Yarıçap 60 km'den 10 km'ye inince taranan alan 36 kat küçülüyor. Rastgele
örnekleme aynı kalırsa isabet oranı da aynı oranda düşer ve Tıkla Gelsin
pratikte hiç sonuç vermez. Yani yarıçap filtresini eklemek, farkında olmadan
o platformu kapatmak olur.

Kök neden: mağaza koordinatı ancak mağaza detayı çekilince öğreniliyor,
dolayısıyla örneklemeden önce filtrelenemiyor. `_fetch_store_detail` de
cache'li değil.

### Çözüm

`slug -> (lat, lng)` koordinat indeksi, mevcut `utils.get_cached` altyapısıyla
7 gün TTL ile saklanıyor.

- Arama akışı: indeksi oku, yarıçap içindeki mağazaları seç, yalnızca onların
  kataloğunu çek.
- İndeks kurulumu: tüm sitemap çiftleri için `_fetch_store_detail`, 8 paralel.
  Tahmini 2-4 dakika.
- `python yemek2.py --warm-tiklagelsin` komutu indeksi önceden kuruyor.
- İndeks yoksa arama mevcut rastgele örnekleme davranışına düşüyor ve
  açıklayıcı bir uyarı basıyor. Hiçbir kullanıcı aramasında 2-4 dakika
  beklemiyor.

Yan fayda: indeks kurulduktan sonra her arama bugünkünden **hızlanıyor**,
çünkü yarıçap dışında kalıp boşa giden onlarca katalog isteği ortadan
kalkıyor.

## Filtre ve sıralama

`yemek2.py` içine tek fonksiyon:

```python
def filter_by_radius(results, radius_km):
    """distance_km None olanlar (mesafesi bilinmeyen) korunur."""
    return [r for r in results
            if r.get('distance_km') is None or r['distance_km'] <= radius_km]
```

Çağrı yeri: `_run_platform_searches` sonrası, mevcut `_normalize_result_prices`
ile aynı nokta. Ardından `sort_results(..., 'price')` **hiç değişmeden**
çalışıyor.

Filtre yalnızca kullanıcı koordinatı geldiğinde (`origin['is_user']` doğruyken)
çalışıyor. Koordinat yoksa hiç çağrılmıyor — şehir merkezine olan mesafeye göre
filtrelemek anlamsız olurdu.

Sıralama koduna dokunulmuyor. Filtre ve sıralama ayrı sorumluluklar olarak
kalıyor.

## Kenar durumları

| Durum | Davranış |
|---|---|
| `lat`/`lng`'den yalnızca biri geldi | Doğrulama hatası |
| `lat` aralık dışı (`-90..90` değil) | Doğrulama hatası |
| `lng` aralık dışı (`-180..180` değil) | Doğrulama hatası |
| `radius_km <= 0` | Doğrulama hatası |
| İkisi de yok | Şehir merkezi, yarıçap filtresi yok (bugünkü davranış) |
| Getir/Trendyol `distance` alanını döndürmedi | `distance_km = None`, filtreden muaf |

Eksik koordinatta sessizce şehir merkezine düşmüyoruz: bu, kullanıcıya yanlış
sonucu doğru gibi gösterir. Türkiye sınır kontrolü de yapmıyoruz — gereksiz
kısıt.

API şeması değişip `distance` alanı kaybolursa sonuçları atmak, sessizce tüm
platformu kaybetmek demek olurdu. Bu yüzden eksik mesafe "muaf" olarak
işleniyor.

## Şeffaflık

- `counts` sözlüğüne `distance_unknown` sayacı: tüm platformlar toplamında kaç
  sonucun `distance_km` değeri `None`, cevapta görünüyor.
- CLI çıktısına mesafe kolonu; bilinmeyen mesafe `-` olarak basılıyor.

## Test

`tests/test_core.py` içine, sahte veriyle:

- `filter_by_radius`: yarıçap içi korunuyor, dışı atılıyor, `None` muaf.
- `resolve_search_origin`: koordinat verildi → kullanıcı koordinatı ve
  `is_user=True`; verilmedi → şehir merkezi ve `is_user=False`.
- Doğrulama: tek koordinat, aralık dışı değer ve `radius_km <= 0` hata
  veriyor.

Canlı API testi yok — mevcut test paketi de ağ bağımlısı değil.

## Geriye dönük uyumluluk

`lat`/`lng` göndermeyen her çağrı bugünkü davranışı birebir koruyor. Yeni
`distance_km` alanı eklenen bir alan, mevcut alanların hiçbiri
değişmiyor/kaldırılmıyor.
