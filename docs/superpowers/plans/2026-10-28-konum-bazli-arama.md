# Konum Bazlı Arama Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aramaya kullanıcı koordinatı girdisi eklemek ve belirlenen yarıçap içindeki mağazalar arasından en ucuzu çıkarmak.

**Architecture:** Kullanıcı koordinatı (`origin`) `SearchRequest`'ten provider'lara kadar iniyor. Her provider sonucuna `distance_km` yazıyor — Getir ve Trendyol'da API'nin kendi verdiği alandan, Tıkla Gelsin'de haversine ile, Migros'ta `None`. `yemek2.py`'deki tek bir `filter_by_radius` adımı yarıçapı uyguluyor, ardından mevcut `sort_results` hiç değişmeden fiyata göre sıralıyor.

**Tech Stack:** Python 3.12, `requests`, `pydantic` v2, FastAPI, `unittest` (pytest yok), Playwright (yalnızca Yemeksepeti).

## Global Constraints

- Varsayılan yarıçap: `10.0` km. İstemci her aramada değiştirebilir.
- `lat`/`lng` gelmezse davranış bugünküyle birebir aynı: şehir merkezi koordinatı, yarıçap filtresi hiç uygulanmaz. Mevcut istemciler ve CLI çağrıları kırılmaz.
- `distance_km is None` = "mesafe bilinmiyor" = **filtreden muaf**. Mesafesi bilinmeyen sonuç asla atılmaz.
- Yarıçap filtresi yalnızca `origin['is_user']` doğruyken çalışır.
- Koordinat aralıkları: `lat` `-90..90`, `lng` `-180..180`. Türkiye sınır kontrolü yapılmaz.
- `lat`/`lng`'den yalnızca biri gelirse doğrulama hatası. Sessizce şehir merkezine düşülmez.
- `radius_km <= 0` doğrulama hatası.
- Migros'a dokunulmaz (koordinat bazlı mağaza arama mevcut endpoint'lerle mümkün değil).
- Mesafeye göre sıralama seçeneği, geocoding, ilçe listesi kapsam dışı.
- Test komutu (proje kökünden): `python -m unittest discover -s tests -t .`
- Tüm testler ağdan bağımsız. Canlı API testi yazılmaz.
- Yeni kod mevcut dosyaların yazım tarzına uyar: provider içi yardımcılar `_` önekli, yorumlar Türkçe ve ASCII (diyakritiksiz).

---

### Task 1: Origin çözümleme ve konum doğrulama (`utils.py`)

Kullanıcı koordinatı varsa onu, yoksa şehir merkezini döndüren tek fonksiyon. "Koordinat yoksa eski davranışa düş" kuralı burada bir kez yazılıyor, beş provider'da tekrar etmiyor.

**Files:**
- Modify: `utils.py` (`get_city_coords` fonksiyonundan hemen sonra, ~`"YARDIMCI FONKSİYONLAR"` bölümü içine)
- Test: `tests/test_core.py`

**Interfaces:**
- Consumes: mevcut `utils.get_city_coords(city)` ve `utils.resolve_city_slug(city)`.
- Produces:
  - `utils.resolve_search_origin(city: str, lat: float | None = None, lng: float | None = None) -> Optional[Dict[str, Any]]` — `{'lat': float, 'lng': float, 'is_user': bool}` veya şehir bilinmiyorsa ve koordinat yoksa `None`.
  - `utils.validate_location(lat, lng, radius_km=None) -> None` — kural ihlalinde `ValueError`.

- [ ] **Step 1: Write the failing test**

`tests/test_core.py` dosyasının sonundaki `if __name__ == '__main__':` bloğunun **üstüne** ekle:

```python
class TestValidateLocation(unittest.TestCase):
    def test_koordinat_yoksa_gecerli(self):
        from utils import validate_location
        validate_location(None, None)
        validate_location(None, None, radius_km=10.0)

    def test_tek_koordinat_hata(self):
        from utils import validate_location
        with self.assertRaises(ValueError):
            validate_location(41.0, None)
        with self.assertRaises(ValueError):
            validate_location(None, 29.0)

    def test_aralik_disi_hata(self):
        from utils import validate_location
        for lat, lng in ((91.0, 29.0), (-91.0, 29.0), (41.0, 181.0), (41.0, -181.0)):
            with self.subTest(lat=lat, lng=lng):
                with self.assertRaises(ValueError):
                    validate_location(lat, lng)

    def test_sinir_degerleri_gecerli(self):
        from utils import validate_location
        validate_location(90.0, 180.0)
        validate_location(-90.0, -180.0)

    def test_radius_sifir_veya_negatif_hata(self):
        from utils import validate_location
        for radius in (0, -1, -0.5):
            with self.subTest(radius=radius):
                with self.assertRaises(ValueError):
                    validate_location(41.0, 29.0, radius_km=radius)


class TestResolveSearchOrigin(unittest.TestCase):
    def test_kullanici_koordinati_onceliklidir(self):
        from utils import resolve_search_origin
        origin = resolve_search_origin('istanbul', lat=41.0431, lng=29.0094)
        self.assertEqual(origin['lat'], 41.0431)
        self.assertEqual(origin['lng'], 29.0094)
        self.assertTrue(origin['is_user'])

    def test_koordinat_yoksa_sehir_merkezi(self):
        from utils import resolve_search_origin
        origin = resolve_search_origin('istanbul')
        self.assertAlmostEqual(origin['lat'], 41.0082)
        self.assertAlmostEqual(origin['lng'], 28.9784)
        self.assertFalse(origin['is_user'])

    def test_alias_sehir_merkezi_cozulur(self):
        from utils import resolve_search_origin
        origin = resolve_search_origin('Bodrum')
        self.assertFalse(origin['is_user'])
        self.assertAlmostEqual(origin['lat'], 37.0343)

    def test_bilinmeyen_sehir_koordinatsiz_none(self):
        from utils import resolve_search_origin
        self.assertIsNone(resolve_search_origin('Narnia'))

    def test_bilinmeyen_sehir_koordinat_varsa_calisir(self):
        from utils import resolve_search_origin
        origin = resolve_search_origin('Narnia', lat=41.0, lng=29.0)
        self.assertTrue(origin['is_user'])

    def test_gecersiz_koordinat_hata(self):
        from utils import resolve_search_origin
        with self.assertRaises(ValueError):
            resolve_search_origin('istanbul', lat=41.0, lng=None)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_core.TestValidateLocation tests.test_core.TestResolveSearchOrigin -v`

Expected: FAIL with `ImportError: cannot import name 'validate_location' from 'utils'`

- [ ] **Step 3: Write minimal implementation**

`utils.py` içinde, `get_city_coords` fonksiyonundan hemen sonraya ekle:

```python
def validate_location(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius_km: Optional[float] = None,
) -> None:
    """Konum girdilerini dogrular, ihlalde ValueError atar.

    Eksik koordinatta sessizce sehir merkezine dusmuyoruz: bu, kullaniciya
    yanlis sonucu dogru gibi gosterir.
    """
    if (lat is None) != (lng is None):
        raise ValueError('lat ve lng birlikte verilmeli (ikisi de ya dolu ya bos).')
    if lat is not None:
        if not -90.0 <= float(lat) <= 90.0:
            raise ValueError(f'lat -90 ile 90 arasinda olmali: {lat}')
        if not -180.0 <= float(lng) <= 180.0:
            raise ValueError(f'lng -180 ile 180 arasinda olmali: {lng}')
    if radius_km is not None and float(radius_km) <= 0:
        raise ValueError(f'radius_km sifirdan buyuk olmali: {radius_km}')


def resolve_search_origin(
    city: str,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Kullanici koordinati varsa onu, yoksa sehir merkezini doner.

    -> {'lat': float, 'lng': float, 'is_user': bool}
    Sehir bilinmiyor ve koordinat da verilmemisse None.
    """
    validate_location(lat, lng)
    if lat is not None:
        return {'lat': float(lat), 'lng': float(lng), 'is_user': True}
    coords = get_city_coords(city)
    if not coords:
        return None
    return {'lat': float(coords['lat']), 'lng': float(coords['lng']), 'is_user': False}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_core.TestValidateLocation tests.test_core.TestResolveSearchOrigin -v`

Expected: PASS (11 test)

- [ ] **Step 5: Run the whole suite to check nothing broke**

Run: `python -m unittest discover -s tests -t .`

Expected: Mevcut tüm testler geçmeye devam ediyor.

- [ ] **Step 6: Commit**

```bash
git add utils.py tests/test_core.py
git commit -m "feat: origin cozumleme ve konum dogrulama ekle

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 2: Yarıçap filtresi (`yemek2.py`)

Tek saf fonksiyon. Mesafesi bilinmeyen (`None`) sonuçlar korunuyor.

**Files:**
- Modify: `yemek2.py` (mevcut `sort_results` fonksiyonundan hemen önce, `_unique_store_count` ile `sort_results` arasına)
- Test: `tests/test_core.py`

**Interfaces:**
- Consumes: yok (saf fonksiyon).
- Produces:
  - `yemek2.filter_by_radius(results: list, radius_km: float) -> list`
  - `yemek2.count_distance_unknown(results: list) -> int`

- [ ] **Step 1: Write the failing test**

`tests/test_core.py` içine, `TestSortResults` sınıfından hemen sonra ekle:

```python
class TestFilterByRadius(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {'product_name': 'yakin', 'distance_km': 2.0},
            {'product_name': 'sinirda', 'distance_km': 10.0},
            {'product_name': 'uzak', 'distance_km': 25.0},
            {'product_name': 'bilinmiyor', 'distance_km': None},
            {'product_name': 'alan_yok'},
        ]

    def test_yaricap_ici_kalir_disi_atilir(self):
        names = [r['product_name'] for r in yemek2.filter_by_radius(self.rows, 10.0)]
        self.assertIn('yakin', names)
        self.assertNotIn('uzak', names)

    def test_sinir_degeri_dahil(self):
        names = [r['product_name'] for r in yemek2.filter_by_radius(self.rows, 10.0)]
        self.assertIn('sinirda', names)

    def test_mesafesi_bilinmeyen_muaf(self):
        # None ve eksik alan ayni sekilde muaf olmali.
        names = [r['product_name'] for r in yemek2.filter_by_radius(self.rows, 1.0)]
        self.assertIn('bilinmiyor', names)
        self.assertIn('alan_yok', names)
        self.assertNotIn('yakin', names)

    def test_siralama_korunur(self):
        out = yemek2.filter_by_radius(self.rows, 100.0)
        self.assertEqual([r['product_name'] for r in out],
                         [r['product_name'] for r in self.rows])

    def test_girdi_listesi_degismez(self):
        yemek2.filter_by_radius(self.rows, 1.0)
        self.assertEqual(len(self.rows), 5)

    def test_bos_liste(self):
        self.assertEqual(yemek2.filter_by_radius([], 10.0), [])


class TestCountDistanceUnknown(unittest.TestCase):
    def test_none_ve_eksik_alan_sayilir(self):
        rows = [
            {'distance_km': 2.0},
            {'distance_km': None},
            {},
        ]
        self.assertEqual(yemek2.count_distance_unknown(rows), 2)

    def test_hepsi_biliniyorsa_sifir(self):
        self.assertEqual(yemek2.count_distance_unknown([{'distance_km': 1.0}]), 0)

    def test_bos_liste_sifir(self):
        self.assertEqual(yemek2.count_distance_unknown([]), 0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_core.TestFilterByRadius tests.test_core.TestCountDistanceUnknown -v`

Expected: FAIL with `AttributeError: module 'yemek2' has no attribute 'filter_by_radius'`

- [ ] **Step 3: Write minimal implementation**

`yemek2.py` içine, `_unique_store_count` fonksiyonundan hemen sonra ekle:

```python
def filter_by_radius(results, radius_km):
    """Yaricap disindaki sonuclari atar.

    distance_km None olanlar (mesafesi bilinmeyen) korunur. API semasi
    degisip distance alani kaybolursa sonuclari atmak, sessizce tum
    platformu kaybetmek demek olurdu.
    """
    return [
        r for r in results
        if r.get('distance_km') is None or r['distance_km'] <= radius_km
    ]


def count_distance_unknown(results):
    """Mesafesi bilinmeyen sonuc sayisi."""
    return sum(1 for r in results if r.get('distance_km') is None)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_core.TestFilterByRadius tests.test_core.TestCountDistanceUnknown -v`

Expected: PASS (9 test)

- [ ] **Step 5: Commit**

```bash
git add yemek2.py tests/test_core.py
git commit -m "feat: yaricap filtresi ve mesafesi bilinmeyen sayaci ekle

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 3: Getir — origin ve `distance_km`

Getir API'si `restaurants` endpoint'ine gönderilen `lat`/`lon`'a göre her restoranda `distance` alanı döndürüyor (2026-10-28'de canlı doğrulandı). Gerçek kullanıcı koordinatını gönderdiğimiz an doğru mesafe hesap yapmadan geliyor.

Kullanıcı koordinatı varsa, İstanbul/Ankara/İzmir için tanımlı çoklu sabit nokta taraması atlanıyor — kullanıcı tek noktada, birden fazla nokta taramak gereksiz istek demek.

**Files:**
- Modify: `providers/getir_provider.py:171-177` (`_candidate_coords`), `providers/getir_provider.py:356-398` (`fetch_and_match` içindeki sonuç sözlüğü), `providers/getir_provider.py:328` (`search_getir_by_coords`), `providers/getir_provider.py:413-429` (`search_dish_in_city_getir`)
- Test: `tests/test_providers.py`

**Interfaces:**
- Consumes: `utils.resolve_search_origin` çıktısı — `{'lat', 'lng', 'is_user'}`. Dikkat: Getir içeride `lon` anahtarı kullanıyor, `lng` değil; dönüşüm `_candidate_coords` içinde yapılıyor.
- Produces:
  - `providers.getir_provider._extract_distance_km(restaurant: dict) -> float | None`
  - `providers.getir_provider._candidate_coords(city_slug, origin=None) -> list[dict]` (her öğe `{'lat', 'lon'}`)
  - `providers.getir_provider.search_getir_by_coords(lat, lon, query, max_stores=300)` — sonuç satırlarına `distance_km` ekliyor
  - `providers.getir_provider.search_dish_in_city_getir(city_slug, query, max_stores=300, origin=None)`

- [ ] **Step 1: Write the failing test**

`tests/test_providers.py` dosyasının sonuna ekle (dosyada `if __name__ == '__main__':` bloğu varsa onun üstüne):

```python
class TestGetirDistance(unittest.TestCase):
    def test_distance_alani_okunur(self):
        from providers.getir_provider import _extract_distance_km
        self.assertEqual(_extract_distance_km({'distance': 3.9}), 3.9)

    def test_distance_yoksa_none(self):
        from providers.getir_provider import _extract_distance_km
        self.assertIsNone(_extract_distance_km({}))

    def test_distance_sayi_degilse_none(self):
        from providers.getir_provider import _extract_distance_km
        self.assertIsNone(_extract_distance_km({'distance': 'yakin'}))
        self.assertIsNone(_extract_distance_km({'distance': None}))

    def test_distance_metin_sayi_cevrilir(self):
        from providers.getir_provider import _extract_distance_km
        self.assertEqual(_extract_distance_km({'distance': '4.2'}), 4.2)


class TestGetirCandidateCoords(unittest.TestCase):
    def test_kullanici_koordinati_tek_nokta(self):
        from providers.getir_provider import _candidate_coords
        origin = {'lat': 41.0431, 'lng': 29.0094, 'is_user': True}
        points = _candidate_coords('istanbul', origin=origin)
        self.assertEqual(points, [{'lat': 41.0431, 'lon': 29.0094}])

    def test_sehir_merkezi_coklu_nokta_korunur(self):
        from providers.getir_provider import _candidate_coords, GETIR_SEARCH_POINTS
        origin = {'lat': 41.0082, 'lng': 28.9784, 'is_user': False}
        points = _candidate_coords('istanbul', origin=origin)
        self.assertEqual(len(points), len(GETIR_SEARCH_POINTS['istanbul']))

    def test_origin_yoksa_eski_davranis(self):
        from providers.getir_provider import _candidate_coords, GETIR_SEARCH_POINTS
        points = _candidate_coords('istanbul')
        self.assertEqual(len(points), len(GETIR_SEARCH_POINTS['istanbul']))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_providers.TestGetirDistance tests.test_providers.TestGetirCandidateCoords -v`

Expected: FAIL with `ImportError: cannot import name '_extract_distance_km'`

- [ ] **Step 3: Add the distance helper**

`providers/getir_provider.py` içinde, `_candidate_coords` fonksiyonundan hemen önce ekle:

```python
def _extract_distance_km(restaurant):
    """Getir restoran objesindeki 'distance' alanini km olarak doner.

    Deger, listeleme isteginde gonderilen lat/lon'a gore hesaplaniyor -
    yani kullanici koordinati gonderildiginde dogrudan dogru mesafe.
    Alan yoksa None: eksik mesafe 'bilinmiyor' olarak islenir, sonuc
    atilmaz.
    """
    value = restaurant.get('distance')
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
```

- [ ] **Step 4: Make `_candidate_coords` accept origin**

`providers/getir_provider.py:171-177` içindeki `_candidate_coords` fonksiyonunu tamamen şu haliyle değiştir:

```python
def _candidate_coords(city_slug, origin=None):
    """Taranacak noktalari doner.

    Kullanici koordinati varsa tek nokta yeter; coklu sabit nokta taramasi
    sehir merkezini genis illerde telafi etmek icindi, kullanici zaten tek
    noktada.
    """
    if origin and origin.get('is_user'):
        return [{'lat': origin['lat'], 'lon': origin['lng']}]

    city_key = _normalize_text(city_slug)
    city_key = CITY_ALIASES.get(city_key, city_key)
    points = GETIR_SEARCH_POINTS.get(city_key)
    if points:
        return points
    return [_resolve_coords(city_key)]
```

- [ ] **Step 5: Run the two test classes to verify they pass**

Run: `python -m unittest tests.test_providers.TestGetirDistance tests.test_providers.TestGetirCandidateCoords -v`

Expected: PASS (7 test)

- [ ] **Step 6: Write `distance_km` into results**

`providers/getir_provider.py` içindeki `fetch_and_match` fonksiyonunda, `restaurant_image_url = _extract_restaurant_image_url(restaurant)` satırının hemen altına ekle:

```python
        restaurant_distance_km = _extract_distance_km(restaurant)
```

Aynı fonksiyondaki `matched.append({...})` sözlüğüne, `'source_type': 'menu_item',` satırının hemen üstüne ekle:

```python
                'distance_km': restaurant_distance_km,
```

- [ ] **Step 7: Thread origin through the search entry point**

`providers/getir_provider.py` içindeki `search_dish_in_city_getir` fonksiyonunu tamamen şu haliyle değiştir:

```python
def search_dish_in_city_getir(city_slug, query, max_stores=300, origin=None):
    _reset_getir_status()
    all_results = []
    for coords in _candidate_coords(city_slug, origin=origin):
        rows = search_getir_by_coords(
            lat=coords['lat'],
            lon=coords['lon'],
            query=query,
            max_stores=max_stores,
        )
        all_results.extend(rows)
        all_results = _dedupe_results(all_results)
        unique_stores = {item.get('store_id') for item in all_results if item.get('store_id')}
        if len(all_results) >= max_stores or len(unique_stores) >= max_stores:
            break
    return _dedupe_results(all_results)[:max_stores]
```

- [ ] **Step 8: Run the whole suite**

Run: `python -m unittest discover -s tests -t .`

Expected: Tüm testler geçiyor.

- [ ] **Step 9: Commit**

```bash
git add providers/getir_provider.py tests/test_providers.py
git commit -m "feat: getir icin kullanici koordinati ve distance_km ekle

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 4: Trendyol — origin ve `distance_km`

Trendyol API'si her restoranda `location.distance` (km) döndürüyor; değer gönderilen `lat`/`lng`'ye göre hesaplanıyor (2026-10-28'de canlı doğrulandı: `{'neighborhoodName': 'Koca Mustafapaşa', 'distance': 3.9}`).

Trendyol'un iki ayrı sonuç üreticisi var — `search_trendyol_by_coords` içindeki menü eşleşmesi ve `_restaurant_to_fallback_result`. İkisine de `distance_km` eklenmesi gerekiyor, yoksa fallback satırları sessizce "mesafesi bilinmeyen" olup filtreden muaf kalır.

**Files:**
- Modify: `providers/trendyol_provider.py:389-409` (`_restaurant_to_fallback_result`), `providers/trendyol_provider.py:412-470` (`search_trendyol_by_coords` sonuç sözlüğü), `providers/trendyol_provider.py:509-515` (`_candidate_coords_for_city`), `providers/trendyol_provider.py:517-532` (`search_dish_in_city_trendyol`)
- Test: `tests/test_providers.py`

**Interfaces:**
- Consumes: `utils.resolve_search_origin` çıktısı — `{'lat', 'lng', 'is_user'}`. Trendyol içeride `lng` anahtarı kullanıyor, dönüşüm gerekmiyor.
- Produces:
  - `providers.trendyol_provider._extract_distance_km(restaurant: dict) -> float | None`
  - `providers.trendyol_provider._candidate_coords_for_city(city_id, origin=None) -> list[dict]` (her öğe `{'lat', 'lng'}`)
  - `providers.trendyol_provider.search_dish_in_city_trendyol(supplier_id, city_id, query, max_stores=300, origin=None)`

- [ ] **Step 1: Write the failing test**

`tests/test_providers.py` içine ekle:

```python
class TestTrendyolDistance(unittest.TestCase):
    def test_location_distance_okunur(self):
        from providers.trendyol_provider import _extract_distance_km
        row = {'location': {'neighborhoodName': 'Koca Mustafapasa', 'distance': 3.9}}
        self.assertEqual(_extract_distance_km(row), 3.9)

    def test_location_yoksa_none(self):
        from providers.trendyol_provider import _extract_distance_km
        self.assertIsNone(_extract_distance_km({}))

    def test_location_var_distance_yok_none(self):
        from providers.trendyol_provider import _extract_distance_km
        self.assertIsNone(_extract_distance_km({'location': {'neighborhoodName': 'x'}}))

    def test_location_sozluk_degilse_none(self):
        from providers.trendyol_provider import _extract_distance_km
        self.assertIsNone(_extract_distance_km({'location': 'Kadikoy'}))

    def test_distance_sayi_degilse_none(self):
        from providers.trendyol_provider import _extract_distance_km
        self.assertIsNone(_extract_distance_km({'location': {'distance': 'yakin'}}))


class TestTrendyolCandidateCoords(unittest.TestCase):
    def test_kullanici_koordinati_tek_nokta(self):
        from providers.trendyol_provider import _candidate_coords_for_city
        origin = {'lat': 41.0431, 'lng': 29.0094, 'is_user': True}
        points = _candidate_coords_for_city(1, origin=origin)
        self.assertEqual(points, [{'lat': 41.0431, 'lng': 29.0094}])

    def test_kullanici_koordinati_bilinmeyen_sehirde_de_calisir(self):
        # Sehir ID cozulemese bile kullanici koordinati aramayi mumkun kilar.
        from providers.trendyol_provider import _candidate_coords_for_city
        origin = {'lat': 41.0, 'lng': 29.0, 'is_user': True}
        self.assertEqual(len(_candidate_coords_for_city(999999, origin=origin)), 1)

    def test_origin_yoksa_eski_davranis(self):
        from providers.trendyol_provider import (
            _candidate_coords_for_city, CITY_SEARCH_POINTS, CITY_SLUG_BY_ID,
        )
        istanbul_id = next(
            cid for cid, slug in CITY_SLUG_BY_ID.items() if slug == 'istanbul'
        )
        points = _candidate_coords_for_city(istanbul_id)
        self.assertEqual(len(points), len(CITY_SEARCH_POINTS['istanbul']))


class TestTrendyolFallbackDistance(unittest.TestCase):
    def test_fallback_satirinda_distance_km_var(self):
        from providers.trendyol_provider import _restaurant_to_fallback_result
        row = _restaurant_to_fallback_result(
            {'id': 7, 'name': 'X', 'kitchen': 'Pizza', 'minBasketPrice': 100,
             'location': {'distance': 5.5}},
            'pizza',
        )
        self.assertEqual(row['distance_km'], 5.5)

    def test_fallback_mesafesiz_none(self):
        from providers.trendyol_provider import _restaurant_to_fallback_result
        row = _restaurant_to_fallback_result(
            {'id': 7, 'name': 'X', 'kitchen': 'Pizza', 'minBasketPrice': 100},
            'pizza',
        )
        self.assertIsNone(row['distance_km'])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_providers.TestTrendyolDistance tests.test_providers.TestTrendyolCandidateCoords tests.test_providers.TestTrendyolFallbackDistance -v`

Expected: FAIL with `ImportError: cannot import name '_extract_distance_km'`

- [ ] **Step 3: Add the distance helper**

`providers/trendyol_provider.py` içinde, `_restaurant_to_fallback_result` fonksiyonundan hemen önce ekle:

```python
def _extract_distance_km(restaurant):
    """Trendyol restoran objesindeki location.distance alanini km olarak doner.

    Deger, listeleme isteginde gonderilen lat/lng'ye gore hesaplaniyor.
    Alan yoksa None: eksik mesafe 'bilinmiyor' olarak islenir.
    """
    location = restaurant.get('location')
    if not isinstance(location, dict):
        return None
    value = location.get('distance')
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
```

- [ ] **Step 4: Write `distance_km` into both result builders**

`providers/trendyol_provider.py` içindeki `_restaurant_to_fallback_result` fonksiyonunun `return {...}` sözlüğüne, `'source_type': source_type,` satırının hemen üstüne ekle:

```python
        'distance_km': _extract_distance_km(restaurant),
```

`search_trendyol_by_coords` içindeki `results.append({...})` sözlüğüne, `'source_type': 'menu_item',` satırının hemen üstüne ekle:

```python
                    'distance_km': _extract_distance_km(restaurant),
```

- [ ] **Step 5: Make `_candidate_coords_for_city` accept origin**

`providers/trendyol_provider.py:509-515` içindeki fonksiyonu tamamen şu haliyle değiştir:

```python
def _candidate_coords_for_city(city_id, origin=None):
    """Taranacak noktalari doner.

    Kullanici koordinati varsa tek nokta yeter ve sehir ID cozulemese bile
    arama yapilabilir.
    """
    if origin and origin.get('is_user'):
        return [{'lat': origin['lat'], 'lng': origin['lng']}]

    slug = CITY_SLUG_BY_ID.get(city_id)
    if slug and slug in CITY_SEARCH_POINTS:
        return CITY_SEARCH_POINTS[slug]
    coords = CITY_COORDS.get(city_id)
    return [coords] if coords else []
```

- [ ] **Step 6: Thread origin through the search entry point**

`providers/trendyol_provider.py:517` içindeki imzayı ve döngüyü değiştir:

```python
def search_dish_in_city_trendyol(supplier_id, city_id, query, max_stores=300, origin=None):
    _reset_trendyol_status()
    _ = supplier_id
    all_results = []
    for coords in _candidate_coords_for_city(city_id, origin=origin):
```

Fonksiyonun geri kalanı değişmiyor.

- [ ] **Step 7: Run the whole suite**

Run: `python -m unittest discover -s tests -t .`

Expected: Tüm testler geçiyor.

- [ ] **Step 8: Commit**

```bash
git add providers/trendyol_provider.py tests/test_providers.py
git commit -m "feat: trendyol icin kullanici koordinati ve distance_km ekle

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 5: Tıkla Gelsin — koordinat indeksi ve yarıçap parametresi

**Neden gerekli:** Tıkla Gelsin şu an sitemap'ten gelen ~3839 mağazayı rastgele karıştırıp `max_stores` kadarını alıyor, sonra her birinin detayını çekip sabit 60 km filtresini uyguluyor. Yarıçap 60 km'den 10 km'ye inince taranan alan 36 kat küçülüyor; rastgele örnekleme aynı kalırsa isabet oranı da aynı oranda düşer ve Tıkla Gelsin pratikte hiç sonuç vermez. Yani yarıçap filtresini eklemek, farkında olmadan o platformu kapatmak olur.

**Kök neden:** mağaza koordinatı ancak mağaza detayı çekilince öğreniliyor, dolayısıyla örneklemeden önce filtrelenemiyor. `_fetch_store_detail` de cache'li değil.

**Çözüm:** `'{brand}/{slug}' -> {'lat', 'lng'}` koordinat indeksi, 7 gün TTL ile `utils.get_cached` üzerinden diske yazılıyor. Arama indeksi okuyup yalnızca yarıçap içindeki mağazaların detay+kataloğunu çekiyor. İndeks yoksa mevcut rastgele örnekleme davranışına düşüp uyarı basıyor — hiçbir kullanıcı aramasında indeks kurulumu beklenmiyor.

İndeks yalnızca `lat`/`lng` tutuyor; `_process_pair` detayı yine çekiyor. Böylece `in_stock` ve mağaza adı canlı veriden geliyor, bayatlamıyor. İndeksin tek işi örnekleme öncesi ön-filtre.

**Files:**
- Modify: `providers/tiklagelsin_provider.py:80-83` (`_STORE_RADIUS_KM` sabiti), `providers/tiklagelsin_provider.py:256-278` (`_parse_product`), `providers/tiklagelsin_provider.py:281-303` (`_process_pair`), `providers/tiklagelsin_provider.py:305-333` (`search_dish_in_city_tiklagelsin`)
- Test: `tests/test_providers.py`

**Interfaces:**
- Consumes: mevcut `_haversine_km(lat1, lng1, lat2, lng2)`, `_get_sitemap_pairs()`, `_fetch_store_detail(brand, slug)`, `utils.get_cached`.
- Produces:
  - `providers.tiklagelsin_provider.TG_COORD_INDEX_KEY = 'tiklagelsin_coords'`
  - `providers.tiklagelsin_provider.TG_COORD_INDEX_TTL = 604800`
  - `providers.tiklagelsin_provider.DEFAULT_RADIUS_KM = 60.0`
  - `providers.tiklagelsin_provider._select_pairs_in_radius(pairs, index, origin, radius_km) -> list[tuple[str, str]]`
  - `providers.tiklagelsin_provider.read_coord_index() -> dict`
  - `providers.tiklagelsin_provider.warm_coord_index() -> dict`
  - `providers.tiklagelsin_provider.search_dish_in_city_tiklagelsin(city_slug, query, max_stores=DEFAULT_MAX_STORES, origin=None, radius_km=None)`

- [ ] **Step 1: Write the failing test**

`tests/test_providers.py` içine ekle:

```python
class TestTiklagelsinSelectPairsInRadius(unittest.TestCase):
    def setUp(self):
        # Istanbul merkezi referans; ~0.01 derece enlem ~1.1 km.
        self.index = {
            'bk/yakin-s-00000001': {'lat': 41.0100, 'lng': 28.9790},
            'bk/uzak-s-00000002': {'lat': 39.9334, 'lng': 32.8597},
            'bk/indekste-yok-s-00000003': {'lat': 41.0090, 'lng': 28.9780},
        }
        self.origin = {'lat': 41.0082, 'lng': 28.9784, 'is_user': True}

    def test_yaricap_icindekiler_secilir(self):
        from providers.tiklagelsin_provider import _select_pairs_in_radius
        pairs = [('bk', 'yakin-s-00000001'), ('bk', 'uzak-s-00000002')]
        out = _select_pairs_in_radius(pairs, self.index, self.origin, 10.0)
        self.assertEqual(out, [('bk', 'yakin-s-00000001')])

    def test_indekste_olmayan_cift_atlanir(self):
        from providers.tiklagelsin_provider import _select_pairs_in_radius
        pairs = [('bk', 'hic-yok-s-00000009')]
        self.assertEqual(_select_pairs_in_radius(pairs, self.index, self.origin, 10.0), [])

    def test_bos_indeks_bos_sonuc(self):
        from providers.tiklagelsin_provider import _select_pairs_in_radius
        pairs = [('bk', 'yakin-s-00000001')]
        self.assertEqual(_select_pairs_in_radius(pairs, {}, self.origin, 10.0), [])

    def test_bozuk_indeks_girdisi_atlanir(self):
        from providers.tiklagelsin_provider import _select_pairs_in_radius
        index = {
            'bk/a-s-00000001': {'lat': None, 'lng': 28.9},
            'bk/b-s-00000002': {'lng': 28.9},
            'bk/c-s-00000003': 'bozuk',
        }
        pairs = [('bk', 'a-s-00000001'), ('bk', 'b-s-00000002'), ('bk', 'c-s-00000003')]
        self.assertEqual(_select_pairs_in_radius(pairs, index, self.origin, 100.0), [])

    def test_genis_yaricap_hepsini_alir(self):
        from providers.tiklagelsin_provider import _select_pairs_in_radius
        pairs = [('bk', 'yakin-s-00000001'), ('bk', 'uzak-s-00000002')]
        out = _select_pairs_in_radius(pairs, self.index, self.origin, 500.0)
        self.assertEqual(len(out), 2)


class TestTiklagelsinParseProductDistance(unittest.TestCase):
    def test_distance_km_sonuca_yazilir(self):
        from providers.tiklagelsin_provider import _parse_product
        store = {'name': 'X', 'id': 'abc', 'isActive': True}
        product = {'name': 'Lahmacun', 'productId': 'p1', 'price': 50}
        row = _parse_product(store, 'Pide', product, 'https://x', distance_km=4.2)
        self.assertEqual(row['distance_km'], 4.2)

    def test_distance_km_verilmezse_none(self):
        from providers.tiklagelsin_provider import _parse_product
        store = {'name': 'X', 'id': 'abc', 'isActive': True}
        product = {'name': 'Lahmacun', 'productId': 'p1', 'price': 50}
        row = _parse_product(store, 'Pide', product, 'https://x')
        self.assertIsNone(row['distance_km'])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_providers.TestTiklagelsinSelectPairsInRadius tests.test_providers.TestTiklagelsinParseProductDistance -v`

Expected: FAIL with `ImportError: cannot import name '_select_pairs_in_radius'`

- [ ] **Step 3: Replace the fixed radius constant with index settings**

`providers/tiklagelsin_provider.py:80-83` içindeki şu bloğu:

```python
# Sehir merkezine bu yaricap (km) icindeki magazalar dahil edilir. Istanbul
# gibi genis illerde bazi ilceler disinda kalabilir; bkz. modul basi
# ponytail notu.
_STORE_RADIUS_KM = 60
```

şununla değiştir:

```python
# Kullanici yaricap vermezse kullanilan varsayilan (km). Eski sabit
# _STORE_RADIUS_KM davranisiyla ayni: sehir merkezine 60 km.
DEFAULT_RADIUS_KM = 60.0

# slug -> {'lat','lng'} koordinat indeksi. Magaza koordinati ancak detay
# cekilince ogrenildigi icin ornekleme oncesi filtre yapilamiyordu; indeks
# bunu mumkun kiliyor. 7 gun TTL: magaza konumlari nadiren degisir.
TG_COORD_INDEX_KEY = 'tiklagelsin_coords'
TG_COORD_INDEX_TTL = 7 * 24 * 3600
```

- [ ] **Step 4: Add the index helpers and radius selector**

`providers/tiklagelsin_provider.py` içinde, `_process_pair` fonksiyonundan hemen önce ekle:

```python
def read_coord_index():
    """Diskteki koordinat indeksini doner; yoksa/bayatsa bos sozluk.

    fetch_func bos sozluk donduruyor: get_cached bos veriyi cache'e
    yazmadigi icin bu cagri hicbir zaman 3839 istekli indeks kurulumunu
    tetiklemiyor. Kurulum yalnizca warm_coord_index() ile yapilir.
    """
    index = get_cached(TG_COORD_INDEX_KEY, lambda: {}, ttl=TG_COORD_INDEX_TTL)
    return index if isinstance(index, dict) else {}


def _fetch_coord_index():
    """Tum sitemap magazalarinin koordinatini ceker (2-4 dakika)."""
    pairs = list(_get_sitemap_pairs())
    if not pairs:
        return {}

    index = {}

    def fetch_one(pair):
        brand, slug = pair
        detail = _fetch_store_detail(brand, slug)
        if not detail or detail.get('isKKTC'):
            return None
        lat, lng = detail.get('latitude'), detail.get('longitude')
        if lat is None or lng is None:
            return None
        return f'{brand}/{slug}', {'lat': float(lat), 'lng': float(lng)}

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(fetch_one, pair) for pair in pairs]
        for future in as_completed(futures):
            try:
                entry = future.result()
            except Exception as e:
                print(f'  [TiklaGelsin] Indeks girdisi hatasi: {e}')
                continue
            if entry:
                index[entry[0]] = entry[1]

    print(f'  [TiklaGelsin] Koordinat indeksi: {len(index)}/{len(pairs)} magaza')
    return index


def warm_coord_index():
    """Koordinat indeksini bastan kurar ve diske yazar. ttl=0 yeniden cekmeyi zorlar."""
    return get_cached(TG_COORD_INDEX_KEY, _fetch_coord_index, ttl=0)


def _select_pairs_in_radius(pairs, index, origin, radius_km):
    """Indekse gore yaricap icindeki (marka, slug) ciftlerini doner.

    Indekste olmayan veya koordinati bozuk kayitlar atlanir - indeks
    bayatlamis olabilir, bu yuzden _process_pair yaricap kontrolunu
    canli detay verisiyle tekrar yapiyor.
    """
    selected = []
    for brand, slug in pairs:
        entry = index.get(f'{brand}/{slug}')
        if not isinstance(entry, dict):
            continue
        lat, lng = entry.get('lat'), entry.get('lng')
        if lat is None or lng is None:
            continue
        try:
            distance = _haversine_km(origin['lat'], origin['lng'], float(lat), float(lng))
        except (TypeError, ValueError):
            continue
        if distance <= radius_km:
            selected.append((brand, slug))
    return selected
```

Dosyanın en üstündeki import bloğuna `utils` içe aktarımını ekle (zaten `from utils import request_json` varsa `get_cached`'i o satıra ekle, yoksa yeni satır olarak):

```python
from utils import get_cached, request_json
```

Not: `ThreadPoolExecutor` ve `as_completed` dosyada zaten içe aktarılmış durumda — tekrar eklemeyin.

- [ ] **Step 5: Run the selector tests to verify they pass**

Run: `python -m unittest tests.test_providers.TestTiklagelsinSelectPairsInRadius -v`

Expected: PASS (5 test)

- [ ] **Step 6: Thread `distance_km` into `_parse_product` and `_process_pair`**

`providers/tiklagelsin_provider.py` içindeki `_parse_product` imzasını değiştir:

```python
def _parse_product(store, category_name, product, store_url, distance_km=None):
```

Aynı fonksiyonun `return {...}` sözlüğüne, `'source_type': 'menu_item',` satırının hemen üstüne ekle:

```python
        'distance_km': distance_km,
```

`_process_pair` fonksiyonunu tamamen şu haliyle değiştir:

```python
def _process_pair(brand, slug, origin, query, radius_km):
    detail = _fetch_store_detail(brand, slug)
    if not detail or detail.get('isKKTC'):
        return []

    lat, lng = detail.get('latitude'), detail.get('longitude')
    if lat is None or lng is None:
        return []
    distance_km = _haversine_km(origin['lat'], origin['lng'], lat, lng)
    if distance_km > radius_km:
        return []

    catalog = _fetch_store_catalog(detail.get('id'))
    if not catalog:
        return []

    store_url = f'https://www.tiklagelsin.com/restoran/{brand}/{slug}'
    results = []
    for cat_name, product in _iter_catalog_products(catalog):
        if not _matches_query(query, product.get('name', '')):
            continue
        results.append(
            _parse_product(detail, cat_name, product, store_url, distance_km=distance_km)
        )
    return results
```

- [ ] **Step 7: Rewrite the search entry point to use the index**

`providers/tiklagelsin_provider.py` içindeki `search_dish_in_city_tiklagelsin` fonksiyonunu tamamen şu haliyle değiştir:

```python
def search_dish_in_city_tiklagelsin(
    city_slug,
    query,
    max_stores=DEFAULT_MAX_STORES,
    origin=None,
    radius_km=None,
):
    _reset_tiklagelsin_status()

    if origin is None:
        city_key = _normalize_text(city_slug)
        city_key = CITY_ALIASES.get(city_key, city_key)
        city_coords = CITY_COORDS.get(city_key)
        if not city_coords:
            return []
        origin = {'lat': city_coords['lat'], 'lng': city_coords['lng'], 'is_user': False}

    effective_radius = DEFAULT_RADIUS_KM if radius_km is None else float(radius_km)

    pairs = list(_get_sitemap_pairs())
    if not pairs:
        return []

    index = read_coord_index()
    if index:
        candidates = _select_pairs_in_radius(pairs, index, origin, effective_radius)
        print(f'  [TiklaGelsin] Indeksten {len(candidates)} magaza yaricap icinde')
        candidates = candidates[:max_stores]
    else:
        # Indeks yok: eski rastgele ornekleme davranisi. Dar yaricapta
        # isabet orani dusuk olur, bu yuzden sessiz kalmiyoruz.
        print('  [TiklaGelsin] Koordinat indeksi yok, rastgele ornekleme '
              'kullanilacak (dar yaricapta sonuc az olabilir). '
              'Indeksi kurmak icin: python yemek2.py --warm-tiklagelsin')
        random.shuffle(pairs)
        candidates = pairs[:max_stores]

    if not candidates:
        return []

    results = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [
            executor.submit(_process_pair, brand, slug, origin, query, effective_radius)
            for brand, slug in candidates
        ]
        for future in as_completed(futures):
            try:
                results.extend(future.result())
            except Exception as e:
                print(f'  [TiklaGelsin] Paralel islem hatasi: {e}')

    return results
```

- [ ] **Step 8: Run the whole suite**

Run: `python -m unittest discover -s tests -t .`

Expected: Tüm testler geçiyor.

- [ ] **Step 9: Commit**

```bash
git add providers/tiklagelsin_provider.py tests/test_providers.py
git commit -m "feat: tiklagelsin koordinat indeksi ve yaricap parametresi ekle

Sabit 60 km yaricap parametreye donduruldu. Dar yaricapta rastgele
orneklemenin isabet orani dustugu icin slug->koordinat indeksi eklendi;
arama artik yalnizca yaricap icindeki magazalari cekiyor.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 6: Yemeksepeti — koordinat doğrulama ve `distance_km`

Yemeksepeti'nin vendor API'si (`tr.fd-api.com/api/v5/vendors`) `perseus` header'ı istediği için düz `requests` ile sorgulanamıyor (`400 "perseus headers are absent"`). Tasarım aşamasında Playwright üzerinden iki deneme yapıldı, ikisi de hiç vendor yanıtı almadı — site otomatik erişimi blokluyor (bkz. README "Bu Proje Ne Yapiyor - ve Sinirlari").

Bu yüzden ilk adım bir doğrulama probe'u. **İki dal da aşağıda tam olarak yazılı**; probe'un sonucuna göre biri uygulanıyor.

**Files:**
- Create: `scripts/probe_yemeksepeti_coords.py`
- Modify: `providers/yemeksepeti_provider.py:374-417` (`_parse_vendor_to_record`), `providers/yemeksepeti_provider.py:419-444` (`_apply_query_filter`), `providers/yemeksepeti_provider.py:595-600` (`search_dish_in_city_yemeksepeti` imzası)
- Test: `tests/test_providers.py`

**Interfaces:**
- Consumes: mevcut `_to_float`, `_fetch_all_vendors_async`, `_parse_vendor_to_record`.
- Produces:
  - `providers.yemeksepeti_provider.search_dish_in_city_yemeksepeti(city_slug, query, max_stores=300, sitemap_extra=_DEFAULT_SITEMAP_EXTRA, origin=None)`
  - A dalında ek olarak: `providers.yemeksepeti_provider._haversine_km(lat1, lng1, lat2, lng2) -> float`
  - Her iki dalda: sonuç satırlarında `distance_km` anahtarı mevcut.

- [ ] **Step 1: Write the probe script**

`scripts/probe_yemeksepeti_coords.py` oluştur:

```python
"""Yemeksepeti vendor verisinde koordinat alani var mi?

Calistirma (proje kokunden):
    python scripts/probe_yemeksepeti_coords.py

Vendor API perseus header'i istedigi icin duz requests ile sorgulanamiyor;
bu yuzden provider'in kendi Playwright akisi kullaniliyor.
"""
import asyncio
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import providers.yemeksepeti_provider as ys

COORD_HINTS = ('lat', 'lon', 'address', 'location', 'area', 'district')

_original = ys._parse_vendor_to_record


def spy(data, code, slug, city_filter):
    hits = {
        k: str(v)[:90] for k, v in data.items()
        if any(hint in k.lower() for hint in COORD_HINTS)
    }
    print(f'VENDOR {code}', flush=True)
    if hits:
        for key, value in hits.items():
            print(f'   HIT {key} = {value}', flush=True)
    else:
        print(f'   KOORDINAT ALANI YOK; tum anahtarlar: {sorted(data.keys())}', flush=True)
    return _original(data, code, slug, city_filter)


ys._parse_vendor_to_record = spy

try:
    records = asyncio.run(
        ys._fetch_all_vendors_async([('d335', 'my-salatte-d335')], 'istanbul')
    )
    print(f'RECORDS {len(records)}', flush=True)
    if not records:
        print('HIC VENDOR YANITI YOK -> B dalini uygula', flush=True)
except Exception:
    traceback.print_exc()
    print('PROBE HATASI -> B dalini uygula', flush=True)
```

- [ ] **Step 2: Run the probe (up to two attempts)**

Run: `python scripts/probe_yemeksepeti_coords.py`

Çıktıyı değerlendir:
- `HIT latitude = ...` **ve** `HIT longitude = ...` görünüyorsa → **A dalı** (Step 3A-5A), sonra Step 6.
- `KOORDINAT ALANI YOK` görünüyorsa veya iki denemede de `HIC VENDOR YANITI YOK` / `PROBE HATASI` görünüyorsa → **B dalı** (Step 3B), sonra Step 6.

Hangi dalın seçildiğini ve probe çıktısının ilgili satırını commit mesajına yaz.

- [ ] **Step 3A (yalnızca koordinat varsa): Write the failing test**

`tests/test_providers.py` içine ekle:

```python
class TestYemeksepetiDistance(unittest.TestCase):
    def test_record_koordinat_tasir(self):
        from providers.yemeksepeti_provider import _parse_vendor_to_record
        data = {
            'name': 'X', 'code': 'd335', 'logo': {},
            'latitude': 41.0100, 'longitude': 28.9790,
            'city': {'url_key': 'istanbul'},
            'menus': [],
        }
        record = _parse_vendor_to_record(data, 'd335', 'x-d335', 'istanbul')
        self.assertAlmostEqual(record['lat'], 41.0100)
        self.assertAlmostEqual(record['lng'], 28.9790)

    def test_koordinat_yoksa_none(self):
        from providers.yemeksepeti_provider import _parse_vendor_to_record
        data = {'name': 'X', 'code': 'd335', 'logo': {},
                'city': {'url_key': 'istanbul'}, 'menus': []}
        record = _parse_vendor_to_record(data, 'd335', 'x-d335', 'istanbul')
        self.assertIsNone(record['lat'])
        self.assertIsNone(record['lng'])

    def test_query_filtresi_distance_km_hesaplar(self):
        from providers.yemeksepeti_provider import _apply_query_filter
        records = [{
            'rest_name': 'X', 'rest_id': 'd335', 'store_url': 'https://x',
            'lat': 41.0100, 'lng': 28.9790,
            'products': [{'prod_name': 'Lahmacun', 'prod_id': 'p1',
                          'category': 'Pide', 'price': 50.0,
                          'in_stock': True, 'image_url': ''}],
        }]
        origin = {'lat': 41.0082, 'lng': 28.9784, 'is_user': True}
        rows = _apply_query_filter(records, 'lahmacun', origin=origin)
        self.assertEqual(len(rows), 1)
        self.assertLess(rows[0]['distance_km'], 5.0)

    def test_koordinatsiz_record_distance_km_none(self):
        from providers.yemeksepeti_provider import _apply_query_filter
        records = [{
            'rest_name': 'X', 'rest_id': 'd335', 'store_url': 'https://x',
            'lat': None, 'lng': None,
            'products': [{'prod_name': 'Lahmacun', 'prod_id': 'p1',
                          'category': 'Pide', 'price': 50.0,
                          'in_stock': True, 'image_url': ''}],
        }]
        origin = {'lat': 41.0082, 'lng': 28.9784, 'is_user': True}
        rows = _apply_query_filter(records, 'lahmacun', origin=origin)
        self.assertIsNone(rows[0]['distance_km'])

    def test_origin_yoksa_distance_km_none(self):
        from providers.yemeksepeti_provider import _apply_query_filter
        records = [{
            'rest_name': 'X', 'rest_id': 'd335', 'store_url': 'https://x',
            'lat': 41.0100, 'lng': 28.9790,
            'products': [{'prod_name': 'Lahmacun', 'prod_id': 'p1',
                          'category': 'Pide', 'price': 50.0,
                          'in_stock': True, 'image_url': ''}],
        }]
        rows = _apply_query_filter(records, 'lahmacun')
        self.assertIsNone(rows[0]['distance_km'])
```

Run: `python -m unittest tests.test_providers.TestYemeksepetiDistance -v`

Expected: FAIL with `KeyError: 'lat'`

- [ ] **Step 4A (yalnızca koordinat varsa): Implement**

`providers/yemeksepeti_provider.py` dosyasının en üstündeki import bloğuna ekle:

```python
import math
```

`_parse_vendor_to_record` fonksiyonundan hemen önce ekle:

```python
def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _coord_or_none(value) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
```

`_parse_vendor_to_record` fonksiyonunun `return {...}` sözlüğüne, `'products': products,` satırının hemen üstüne ekle:

```python
        'lat': _coord_or_none(data.get('latitude')),
        'lng': _coord_or_none(data.get('longitude')),
```

`_apply_query_filter` fonksiyonunun imzasını ve gövdesinin başını değiştir:

```python
def _apply_query_filter(vendor_records: List[Dict], query: str, origin: Optional[Dict] = None) -> List[Dict]:
    """Cache'teki vendor record'larına query filtresi uygular."""
    results = []
    for rec in vendor_records:
        store_url = rec['store_url']
        rec_lat, rec_lng = rec.get('lat'), rec.get('lng')
        if origin and rec_lat is not None and rec_lng is not None:
            distance_km = _haversine_km(origin['lat'], origin['lng'], rec_lat, rec_lng)
        else:
            distance_km = None
        for prod in rec['products']:
```

Aynı fonksiyondaki `results.append({...})` sözlüğüne, `'source_type': 'menu_item',` satırının hemen üstüne ekle:

```python
                'distance_km': distance_km,
```

`search_dish_in_city_yemeksepeti` imzasını değiştir:

```python
def search_dish_in_city_yemeksepeti(
    city_slug: str,
    query: str,
    max_stores: int = 300,
    sitemap_extra: int = _DEFAULT_SITEMAP_EXTRA,
    origin: Optional[Dict] = None,
) -> List[Dict]:
```

Aynı fonksiyonun sonundaki `results = _apply_query_filter(vendor_records, query)` satırını şununla değiştir:

```python
    results = _apply_query_filter(vendor_records, query, origin=origin)
```

- [ ] **Step 5A (yalnızca koordinat varsa): Run tests**

Run: `python -m unittest tests.test_providers.TestYemeksepetiDistance -v`

Expected: PASS (5 test)

- [ ] **Step 3B (yalnızca koordinat yoksa veya probe sonuçsuzsa): Implement the exempt branch**

Yemeksepeti sonuçları Migros gibi "mesafesi bilinmeyen" olup filtreden muaf kalıyor. Yalnızca iki değişiklik:

`providers/yemeksepeti_provider.py` içindeki `_apply_query_filter` fonksiyonunun `results.append({...})` sözlüğüne, `'source_type': 'menu_item',` satırının hemen üstüne ekle:

```python
                # Vendor API koordinat alani vermiyor (probe ile dogrulandi,
                # 2026-10-28). Mesafe bilinmiyor -> yaricap filtresinden muaf.
                'distance_km': None,
```

`search_dish_in_city_yemeksepeti` imzasını, çağıranların `origin` geçebilmesi için değiştir (değer kullanılmıyor, çağrı tarafı tek tip kalıyor):

```python
def search_dish_in_city_yemeksepeti(
    city_slug: str,
    query: str,
    max_stores: int = 300,
    sitemap_extra: int = _DEFAULT_SITEMAP_EXTRA,
    origin: Optional[Dict] = None,
) -> List[Dict]:
```

Fonksiyon gövdesinin başına, `_reset_yemeksepeti_status()` satırının hemen altına ekle:

```python
    # origin kullanilmiyor: vendor API koordinat vermiyor. Imza, cagri
    # tarafinin tum provider'lara ayni sekilde origin gecebilmesi icin var.
    _ = origin
```

Ardından `tests/test_providers.py` içine tek test ekle:

```python
class TestYemeksepetiDistanceExempt(unittest.TestCase):
    def test_distance_km_none_olarak_doner(self):
        from providers.yemeksepeti_provider import _apply_query_filter
        records = [{
            'rest_name': 'X', 'rest_id': 'd335', 'store_url': 'https://x',
            'products': [{'prod_name': 'Lahmacun', 'prod_id': 'p1',
                          'category': 'Pide', 'price': 50.0,
                          'in_stock': True, 'image_url': ''}],
        }]
        rows = _apply_query_filter(records, 'lahmacun')
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]['distance_km'])
```

Run: `python -m unittest tests.test_providers.TestYemeksepetiDistanceExempt -v`

Expected: PASS (1 test)

- [ ] **Step 6: Run the whole suite and commit**

Run: `python -m unittest discover -s tests -t .`

Expected: Tüm testler geçiyor.

```bash
git add providers/yemeksepeti_provider.py tests/test_providers.py scripts/probe_yemeksepeti_coords.py
git commit -m "feat: yemeksepeti sonuclarina distance_km ekle

Probe sonucu commit gecmisine not dusuldu: vendor API koordinat
aliyor/almiyor.

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 7: Çekirdek akış — origin dağıtımı ve yarıçap filtresi (`yemek2.py`)

`_run_platform_searches` origin ve yarıçapı provider'lara dağıtıyor, `search_with_args` filtreyi uyguluyor. Migros sonuçlarına tutarlı yanıt şekli için açık `distance_km: None` ekleniyor.

**Files:**
- Modify: `providers/migros_provider.py:363-404` (`_build_result` sonuç sözlüğü), `yemek2.py:134-180` (`_run_platform_searches`), `yemek2.py:82-95` (provider sarmalayıcıları), `yemek2.py:286-...` (`search_with_args`)
- Test: `tests/test_core.py`

**Interfaces:**
- Consumes: Task 1'den `utils.resolve_search_origin`, Task 2'den `yemek2.filter_by_radius` ve `yemek2.count_distance_unknown`, Task 3-6'dan `origin` / `radius_km` parametreli provider imzaları.
- Produces:
  - `yemek2._run_platform_searches(..., origin=None, radius_km=None)` — mevcut tüm parametreler aynı kalıyor, sonuna bu ikisi ekleniyor.
  - `yemek2.apply_location_filter(grouped: dict, origin, radius_km) -> dict` — `origin['is_user']` yanlışsa `grouped`'ı değiştirmeden döner.

- [ ] **Step 1: Write the failing test**

`tests/test_core.py` içine, `TestCountDistanceUnknown` sınıfından sonra ekle:

```python
class TestApplyLocationFilter(unittest.TestCase):
    def setUp(self):
        self.grouped = {
            'migros': [{'product_name': 'm', 'distance_km': None}],
            'getir': [
                {'product_name': 'g_yakin', 'distance_km': 3.0},
                {'product_name': 'g_uzak', 'distance_km': 40.0},
            ],
        }

    def test_kullanici_koordinatiyla_filtreler(self):
        origin = {'lat': 41.0, 'lng': 29.0, 'is_user': True}
        out = yemek2.apply_location_filter(self.grouped, origin, 10.0)
        self.assertEqual([r['product_name'] for r in out['getir']], ['g_yakin'])
        # Mesafesi bilinmeyen Migros satiri korunur.
        self.assertEqual(len(out['migros']), 1)

    def test_sehir_merkezinde_filtre_yok(self):
        origin = {'lat': 41.0, 'lng': 29.0, 'is_user': False}
        out = yemek2.apply_location_filter(self.grouped, origin, 10.0)
        self.assertEqual(len(out['getir']), 2)

    def test_origin_none_filtre_yok(self):
        out = yemek2.apply_location_filter(self.grouped, None, 10.0)
        self.assertEqual(len(out['getir']), 2)

    def test_radius_none_filtre_yok(self):
        origin = {'lat': 41.0, 'lng': 29.0, 'is_user': True}
        out = yemek2.apply_location_filter(self.grouped, origin, None)
        self.assertEqual(len(out['getir']), 2)

    def test_girdi_bozulmaz(self):
        origin = {'lat': 41.0, 'lng': 29.0, 'is_user': True}
        yemek2.apply_location_filter(self.grouped, origin, 10.0)
        self.assertEqual(len(self.grouped['getir']), 2)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_core.TestApplyLocationFilter -v`

Expected: FAIL with `AttributeError: module 'yemek2' has no attribute 'apply_location_filter'`

- [ ] **Step 3: Implement `apply_location_filter`**

`yemek2.py` içinde, Task 2'de eklenen `count_distance_unknown` fonksiyonundan hemen sonra ekle:

```python
def apply_location_filter(grouped, origin, radius_km):
    """Yaricap filtresini platform gruplarina uygular.

    Yalnizca kullanici koordinati varken calisir: sehir merkezine olan
    mesafeye gore filtrelemek anlamsiz olurdu.
    """
    if not origin or not origin.get('is_user') or radius_km is None:
        return grouped
    return {key: filter_by_radius(rows, radius_km) for key, rows in grouped.items()}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_core.TestApplyLocationFilter -v`

Expected: PASS (5 test)

- [ ] **Step 5: Add explicit `distance_km` to Migros results**

`providers/migros_provider.py` içindeki `_build_result` fonksiyonunun döndürdüğü sözlüğe, `'source_type': 'menu_item',` satırının hemen üstüne ekle (eğer `source_type` anahtarı yoksa sözlüğün sonuna ekle):

```python
        # Migros koordinat bazli magaza aramasi desteklemiyor (search/stores
        # endpoint'i latitude/longitude'u yok sayiyor, dogrulandi 2026-10-28).
        # Mesafe bilinmiyor -> yaricap filtresinden muaf.
        'distance_km': None,
```

- [ ] **Step 6: Thread origin and radius through `_run_platform_searches`**

`yemek2.py:82-95` arasındaki provider sarmalayıcılarını şu haliyle değiştir:

```python
def _search_trendyol_suppliers(trendyol_city_id, query, max_stores, origin=None):
    return search_dish_in_city_trendyol(1, trendyol_city_id, query, max_stores=max_stores, origin=origin)


def _search_getir(city, query, max_stores, origin=None):
    return search_dish_in_city_getir(city, query, max_stores=max_stores, origin=origin)


def _search_yemeksepeti(city, query, max_stores, origin=None):
    return search_dish_in_city_yemeksepeti(city, query, max_stores=max_stores, origin=origin)


def _search_tiklagelsin(city, query, max_stores, origin=None, radius_km=None):
    return search_dish_in_city_tiklagelsin(
        city, query, max_stores=max_stores, origin=origin, radius_km=radius_km
    )
```

`_run_platform_searches` imzasına, `use_migros_parallel=False,` satırından sonra ekle:

```python
    origin=None,
    radius_km=None,
```

Aynı fonksiyondaki job tanımlarını şu haliyle değiştir (Migros satırları değişmiyor):

```python
    if selected_platform in ('all', 'trendyol') and trendyol_city_id:
        jobs.append(('trendyol', lambda: _search_trendyol_suppliers(trendyol_city_id, query, max_stores, origin)))
    if selected_platform in ('all', 'getir') and getir_city:
        jobs.append(('getir', lambda: _search_getir(getir_city, query, max_stores, origin)))
    if selected_platform in ('all', 'yemeksepeti') and yemeksepeti_city:
        _ys_city = yemeksepeti_city
        jobs.append(('yemeksepeti', lambda: _search_yemeksepeti(_ys_city, query, max_stores, origin)))
    if selected_platform in ('all', 'tiklagelsin') and tiklagelsin_city:
        _tg_city = tiklagelsin_city
        jobs.append(('tiklagelsin', lambda: _search_tiklagelsin(_tg_city, query, max_stores, origin, radius_km)))
```

- [ ] **Step 7: Run the whole suite**

Run: `python -m unittest discover -s tests -t .`

Expected: Tüm testler geçiyor.

- [ ] **Step 8: Commit**

```bash
git add yemek2.py providers/migros_provider.py tests/test_core.py
git commit -m "feat: origin ve yaricapi provider'lara dagit, konum filtresini uygula

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 8: API sözleşmesi (`yemek_mobil/models.py`, `yemek_mobil/service.py`, `yemek_mobil/app.py`)

İstemci `lat`/`lng`/`radius_km` yolluyor, cevapta `distance_unknown` sayacı dönüyor.

**Files:**
- Modify: `yemek_mobil/models.py:5-17` (`SearchRequest`), `yemek_mobil/models.py:20-31` (`SearchCounts`), `yemek_mobil/service.py:1-21` (içe aktarımlar), `yemek_mobil/service.py:86-130` (arama ve gruplama), `yemek_mobil/app.py:23-28` (`/options`)
- Test: `tests/test_core.py`

**Interfaces:**
- Consumes: Task 1'den `utils.resolve_search_origin` ve `utils.validate_location`; Task 2'den `yemek2.count_distance_unknown`; Task 7'den `yemek2.apply_location_filter` ve `_run_platform_searches(..., origin=, radius_km=)`.
- Produces: `SearchRequest.lat`, `SearchRequest.lng`, `SearchRequest.radius_km`, `SearchCounts.distance_unknown`.

- [ ] **Step 1: Write the failing test**

`tests/test_core.py` içindeki `TestApiContract` sınıfına şu testleri ekle:

```python
    def test_tek_koordinat_400_doner(self):
        resp = self.client.post('/search', json={
            'query': 'lahmacun', 'city': 'istanbul', 'lat': 41.0,
        })
        self.assertEqual(resp.status_code, 422)

    def test_aralik_disi_koordinat_reddedilir(self):
        resp = self.client.post('/search', json={
            'query': 'lahmacun', 'city': 'istanbul', 'lat': 91.0, 'lng': 29.0,
        })
        self.assertEqual(resp.status_code, 422)

    def test_negatif_radius_reddedilir(self):
        resp = self.client.post('/search', json={
            'query': 'lahmacun', 'city': 'istanbul', 'radius_km': 0,
        })
        self.assertEqual(resp.status_code, 422)

    def test_options_varsayilan_yaricapi_bildirir(self):
        body = self.client.get('/options').json()
        self.assertEqual(body['default_radius_km'], 10.0)
```

Ayrıca aynı dosyaya yeni bir sınıf ekle:

```python
class TestSearchRequestLocation(unittest.TestCase):
    def test_varsayilan_yaricap_on_km(self):
        from yemek_mobil.models import SearchRequest
        req = SearchRequest(query='lahmacun', city='istanbul')
        self.assertEqual(req.radius_km, 10.0)
        self.assertIsNone(req.lat)
        self.assertIsNone(req.lng)

    def test_gecerli_koordinat_kabul_edilir(self):
        from yemek_mobil.models import SearchRequest
        req = SearchRequest(query='lahmacun', city='istanbul', lat=41.0431, lng=29.0094)
        self.assertEqual(req.lat, 41.0431)

    def test_tek_koordinat_hata(self):
        from pydantic import ValidationError
        from yemek_mobil.models import SearchRequest
        with self.assertRaises(ValidationError):
            SearchRequest(query='lahmacun', city='istanbul', lat=41.0)

    def test_aralik_disi_koordinat_hata(self):
        from pydantic import ValidationError
        from yemek_mobil.models import SearchRequest
        with self.assertRaises(ValidationError):
            SearchRequest(query='lahmacun', city='istanbul', lat=91.0, lng=29.0)

    def test_sifir_radius_hata(self):
        from pydantic import ValidationError
        from yemek_mobil.models import SearchRequest
        with self.assertRaises(ValidationError):
            SearchRequest(query='lahmacun', city='istanbul', radius_km=0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_core.TestSearchRequestLocation -v`

Expected: FAIL — `radius_km` alanı yok, `AssertionError` veya `ValidationError` beklenmedik şekilde atılmıyor.

- [ ] **Step 3: Add the request fields and validator**

`yemek_mobil/models.py` dosyasının en üstündeki içe aktarımı değiştir:

```python
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, model_validator

from utils import validate_location
```

`SearchRequest` sınıfına, `include_raw: bool = False` satırından sonra ekle:

```python
    lat: float | None = Field(None, description="Kullanici enlemi (-90..90)")
    lng: float | None = Field(None, description="Kullanici boylami (-180..180)")
    radius_km: float = Field(10.0, gt=0, description="Yaricap (km), yalnizca lat/lng verildiginde uygulanir")

    @model_validator(mode='after')
    def _check_location(self):
        # Dogrulama kurali utils'te tek yerde: CLI de ayni fonksiyonu cagiriyor.
        validate_location(self.lat, self.lng, self.radius_km)
        return self
```

`SearchCounts` sınıfına, `tiklagelsin_stores: int = 0` satırından sonra ekle:

```python
    distance_unknown: int = 0
```

- [ ] **Step 4: Run the model tests to verify they pass**

Run: `python -m unittest tests.test_core.TestSearchRequestLocation -v`

Expected: PASS (5 test)

- [ ] **Step 5: Wire the service layer**

`yemek_mobil/service.py` dosyasının `from yemek2 import (` bloğuna şu iki adı ekle (alfabetik sırayı koru):

```python
    apply_location_filter,
    count_distance_unknown,
```

`from utils import write_search_log` satırını şununla değiştir:

```python
from utils import resolve_search_origin, write_search_log
```

`platform_results = _run_platform_searches(` çağrısından **hemen önce** ekle:

```python
    origin = resolve_search_origin(req.city, lat=req.lat, lng=req.lng)
```

Aynı çağrının `use_migros_parallel=req.migros_parallel,` satırından sonra ekle:

```python
        origin=origin,
        radius_km=req.radius_km,
    )
```

(Mevcut kapanış parantezini çift yazmamaya dikkat et — satırı değiştiriyorsun, eklemiyor.)

Gruplama döngüsünden **hemen sonra**, `all_rows = grouped["migros"] + ...` satırının **üstüne** ekle:

```python
    grouped = apply_location_filter(grouped, origin, req.radius_km)
```

`counts` sözlüğüne, `"tiklagelsin_stores": ...` satırından sonra ekle:

```python
        "distance_unknown": count_distance_unknown(all_rows),
```

`meta` sözlüğüne, `"sort_by": req.sort_by,` satırından sonra ekle:

```python
            "lat": req.lat,
            "lng": req.lng,
            "radius_km": req.radius_km,
```

- [ ] **Step 6: Expose the default radius in `/options`**

`yemek_mobil/app.py` içindeki `/options` dönüşünü şu haliyle değiştir:

```python
@app.get("/options")
def options():
    return {
        "platforms": ["all"] + list(PLATFORM_TIMEOUT_SECONDS),
        "sort_by": ["price", "price_desc", "store", "name"],
        "default_radius_km": 10.0,
    }
```

- [ ] **Step 7: Run the whole suite**

Run: `python -m unittest discover -s tests -t .`

Expected: Tüm testler geçiyor.

- [ ] **Step 8: Commit**

```bash
git add yemek_mobil/models.py yemek_mobil/service.py yemek_mobil/app.py tests/test_core.py
git commit -m "feat: API'ye lat/lng/radius_km ve distance_unknown ekle

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 9: CLI — konum flag'leri, mesafe kolonu ve indeks ısıtma

**Files:**
- Modify: `yemek2.py` (`search_with_args` içindeki arama çağrısı, gruplama ve yazdırma döngüsü; `main` içindeki argparse tanımları)
- Test: elle doğrulama (CLI çıktısı); otomatik test Task 1-8'de kapsandı.

**Interfaces:**
- Consumes: Task 1'den `utils.resolve_search_origin` ve `utils.validate_location`; Task 2 ve 7'den `filter_by_radius`, `count_distance_unknown`, `apply_location_filter`; Task 5'ten `providers.tiklagelsin_provider.warm_coord_index`.
- Produces: `--lat`, `--lng`, `--radius`, `--warm-tiklagelsin` CLI flag'leri.

- [ ] **Step 1: Add the argparse flags**

`yemek2.py` içindeki `main()` fonksiyonunda, `parser.add_argument('--only-priced', ...)` satırından sonra ekle:

```python
    parser.add_argument('--lat', type=float, default=None, help='Kullanici enlemi (--lng ile birlikte verilmeli)')
    parser.add_argument('--lng', type=float, default=None, help='Kullanici boylami (--lat ile birlikte verilmeli)')
    parser.add_argument('--radius', type=float, default=10.0, help='Yaricap (km), yalnizca --lat/--lng ile birlikte uygulanir')
    parser.add_argument('--warm-tiklagelsin', action='store_true', help='Tikla Gelsin koordinat indeksini kurar (2-4 dakika)')
```

- [ ] **Step 2: Handle the warm flag and validate input**

`yemek2.py` içindeki `main()` fonksiyonunda, mevcut şu bloğun hemen altına:

```python
    if args.clear_cache:
        clear_cache()
        return
```

şunu ekle:

```python
    if args.warm_tiklagelsin:
        from providers.tiklagelsin_provider import warm_coord_index
        print('[*] Tikla Gelsin koordinat indeksi kuruluyor (2-4 dakika)...')
        index = warm_coord_index()
        print(f'[OK] Koordinat indeksi hazir: {len(index)} magaza')
        return

    try:
        validate_location(args.lat, args.lng, args.radius)
    except ValueError as e:
        print(f'HATA: {e}')
        return
```

`yemek2.py` dosyasının en üstündeki `from utils import ...` satırına `resolve_search_origin` ve `validate_location` ekle:

```python
from utils import (
    get_cached as shared_get_cached,
    clear_cache as shared_clear_cache,
    resolve_city_slug,
    resolve_search_origin,
    validate_location,
    write_search_log,
    setup_logger,
)
```

- [ ] **Step 3: Thread origin into the search call**

`yemek2.py` içindeki `search_with_args` fonksiyonunda, `print(f"\n[*] '{args.query}' araniyor ({args.city})...\n")` satırının **üstüne** ekle:

```python
    # getattr: search_with_args CLI disindan da cagrilabiliyor, eski
    # cagiricilarda bu flag'ler yok.
    user_lat = getattr(args, 'lat', None)
    user_lng = getattr(args, 'lng', None)
    radius_km = getattr(args, 'radius', None)
    origin = resolve_search_origin(args.city, lat=user_lat, lng=user_lng)
    if origin and origin['is_user']:
        print(f"[*] Konum: {origin['lat']:.4f}, {origin['lng']:.4f} (yaricap {radius_km} km)")
```

Aynı fonksiyondaki `platform_results = _run_platform_searches(` çağrısının `use_migros_parallel=args.parallel,` satırından sonra ekle:

```python
        origin=origin,
        radius_km=radius_km,
    )
```

(Mevcut kapanış parantezini değiştiriyorsun, yenisini eklemiyorsun.)

- [ ] **Step 4: Apply the filter in the CLI path**

`yemek2.py` içindeki `search_with_args` fonksiyonunda, `prepared_groups = []` satırının **üstüne** ekle:

```python
    if origin and origin.get('is_user') and radius_km is not None:
        platform_groups = [
            (name, filter_by_radius(items, radius_km)) for name, items in platform_groups
        ]
```

`counts` sözlüğüne, `"tiklagelsin_stores": ...` satırından sonra ekle:

```python
        "distance_unknown": count_distance_unknown(all_rows),
```

`meta` sözlüğüne, `"sort_by": args.sort,` satırından sonra ekle:

```python
            "lat": user_lat,
            "lng": user_lng,
            "radius_km": radius_km,
```

- [ ] **Step 5: Add the distance column to the output**

`yemek2.py` içindeki `search_with_args` fonksiyonunun yazdırma döngüsünde, `price_label = f"{price_str} TL" if price_str != 'N/A' else 'N/A'` satırından sonra ekle:

```python
            distance = r.get('distance_km')
            dist_label = f"{distance:.1f} km" if distance is not None else '-'
```

Aynı döngüdeki iki `print` satırını şunlarla değiştir:

```python
            if discounted > 0 and discounted != price:
                disc_str = _format_price(discounted)
                disc_label = f"{disc_str} TL" if disc_str != 'N/A' else 'N/A'
                print(f"{site:15} | {store:25} | {product:30} | {dist_label:>8} | {price_label} -> {disc_label}")
            else:
                print(f"{site:15} | {store:25} | {product:30} | {dist_label:>8} | {price_label}")
```

- [ ] **Step 6: Update the CLI examples in the epilog**

`yemek2.py` içindeki `main()` fonksiyonunun `epilog` metnindeki `python yemek2.py --clear-cache` satırının **üstüne** ekle:

```
  python yemek2.py -q lahmacun -c istanbul --lat 41.0431 --lng 29.0094 --radius 5
  python yemek2.py --warm-tiklagelsin
```

- [ ] **Step 7: Verify validation rejects bad input**

Run: `python yemek2.py -q lahmacun -c istanbul --lat 41.0`

Expected: `HATA: lat ve lng birlikte verilmeli (ikisi de ya dolu ya bos).` yazıp ağ isteği yapmadan çıkıyor.

Run: `python yemek2.py -q lahmacun -c istanbul --lat 41.0 --lng 29.0 --radius 0`

Expected: `HATA: radius_km sifirdan buyuk olmali: 0.0`

- [ ] **Step 8: Verify a real location search end to end**

Run: `python yemek2.py -q lahmacun -c istanbul --lat 41.0431 --lng 29.0094 --radius 5 --platform getir --only-priced`

Expected: `[*] Konum: 41.0431, 29.0094 (yaricap 5 km)` yazıyor; sonuç tablosunda mesafe kolonu dolu ve her değer 5 km'nin altında.

Run: `python yemek2.py -q lahmacun -c istanbul --platform getir --only-priced`

Expected: Koordinat satırı yazılmıyor, mesafe kolonu `-` veya API'den gelen değerlerle dolu, hiçbir sonuç filtrelenmiyor (eski davranış).

- [ ] **Step 9: Run the whole suite**

Run: `python -m unittest discover -s tests -t .`

Expected: Tüm testler geçiyor.

- [ ] **Step 10: Commit**

```bash
git add yemek2.py
git commit -m "feat: CLI'ya konum flag'leri, mesafe kolonu ve indeks isitma ekle

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

### Task 10: README — konum bazlı arama kullanımı

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: Task 1-9'da eklenen tüm genel arayüzler.
- Produces: yok (dokümantasyon).

- [ ] **Step 1: Document the feature**

`README.md` içine, kullanım örneklerinin bulunduğu bölüme şu alt bölümü ekle:

```markdown
### Konum bazlı arama

Kullanıcı koordinatı verildiğinde arama, yarıçap içindeki mağazalar arasından
en ucuzu çıkarır:

```bash
python yemek2.py -q lahmacun -c istanbul --lat 41.0431 --lng 29.0094 --radius 5
```

- `--lat` ve `--lng` birlikte verilmeli; biri eksikse hata döner.
- `--radius` varsayılanı 10 km. Yalnızca koordinat verildiğinde uygulanır.
- Koordinat verilmezse davranış eskisiyle aynı: şehir merkezi, yarıçap
  filtresi yok.

API tarafında aynı alanlar `POST /search` gövdesinde `lat`, `lng` ve
`radius_km` olarak geçer. Cevaptaki `counts.distance_unknown`, mesafesi
bilinmeyen sonuç sayısını verir.

**Mesafesi bilinmeyen platformlar:** Migros koordinat bazlı mağaza arama
desteklemiyor (`search/stores` endpoint'i `latitude`/`longitude` alanlarını
yok sayıyor). Bu platformun sonuçları `distance_km: null` ile döner ve
yarıçap filtresinden muaf tutulur — fiyat sıralamasında listede kalırlar.

**Tıkla Gelsin koordinat indeksi:** Bu platformda mağaza koordinatı ancak
mağaza detayı çekilince öğrenilebiliyor. Dar yarıçapta rastgele örneklemenin
isabet oranı çok düştüğü için `slug -> koordinat` indeksi tutuluyor (7 gün
önbellek). İndeksi önceden kurmak için:

```bash
python yemek2.py --warm-tiklagelsin
```

İndeks yoksa arama rastgele örneklemeye düşer ve uyarı basar.
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: konum bazli arama kullanimini README'ye ekle

Co-Authored-By: Claude Opus 5 <noreply@anthropic.com>"
```

---

## Self-Review Notları

**Spec kapsamı:** Spec'in her bölümü bir task'a karşılık geliyor — Sözleşme (Task 8), Origin çözümleme (Task 1), Provider değişiklikleri (Task 3-6, Migros Task 7 Step 5), Tıkla Gelsin indeksi (Task 5), Filtre ve sıralama (Task 2 + Task 7), Kenar durumları (Task 1 + Task 8 + Task 9 Step 7), Şeffaflık (Task 7 + Task 8 + Task 9), Test (her task kendi testini taşıyor), Geriye dönük uyumluluk (Task 1/3/4/7'deki "origin yoksa eski davranış" testleri).

**İmza tutarlılığı:** `origin` sözlüğü her yerde `{'lat', 'lng', 'is_user'}`. Tek istisna Getir, içeride `lon` anahtarı kullanıyor; dönüşüm yalnızca `_candidate_coords` içinde yapılıyor ve Task 3 testinde doğrulanıyor. `distance_km` beş provider'ın hepsinde aynı ad. `radius_km` yalnızca Tıkla Gelsin'e parametre olarak iniyor; diğerlerinde filtre merkezde uygulanıyor.

**Spec'te olup planda bilinçli olarak farklı olan:** Spec Tıkla Gelsin indeksinin mağaza adı/ID'sini de tutabileceğini ima etmiyordu; plan yalnızca `lat`/`lng` tutuyor ve detay çekmeye devam ediyor, böylece `in_stock` ve mağaza adı canlı veriden geliyor (bayat veri regresyonu yok).
