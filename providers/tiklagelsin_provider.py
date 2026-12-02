"""
Tıkla Gelsin (TAB Gıda: Burger King, Popeyes, Sbarro, Arby's, Usta Dönerci,
Subway TR...) provider - sitemap + store-detail + store-catalog uc adimli
yaklasim. Yemeksepeti (sitemap kesfi) ile Getir'in (lat/lng sehir filtresi)
melezi; bkz. arastirma_tiklagelsin.md §3.

Adim 1 (requests): sitemap/restoranlar.xml'den (marka, slug) ciftleri
                    (3839 magaza, Yemeksepeti'ndeki sitemap desenine benzer).
Adim 2 (requests): store-detail ile slug -> storeId + lat/lng; sehir
                    yaricapi disinda kalanlar elenir.
Adim 3 (requests): get-store-catalog ile tam menu + fiyat.

Playwright GEREKMEZ (Yemeksepeti'nin aksine) - duz requests yeterli,
canli test bunu dogruladi (bkz. arastirma raporu §5.2). Bot korumasi/
CAPTCHA/JS challenge ile karsilasilmadi.

ONEMLI - README kisitina bilincli istisna: Bu platform diger dorttan
farkli olarak bir 'Authorization: Bearer <token>' basligi ve bir
deviceUniqueId gerektirir. Token kimlik dogrulamasiz alinir ve icinde
kullanici/hesap bilgisi yoktur (satici/partner anahtari degildir), ama
bu README'nin 'ozel authorization basligi eklenmez' kuraline istisnadir.
Detay ve gerekce: README.md 'Bu Proje Ne Yapiyor - ve Sinirlari' ve
arastirma_tiklagelsin.md §5.3.

Koordinat dizini: sitemap'te sehir/koordinat yok, konum yalnizca store-detail'den
gelir. Detaylar _geo dizininde (disk: .cache/tiklagelsin_geo.json, 7 gun)
birikir; her arama en fazla max_stores yeni magazayi indeksler, sehir
filtresi dizinden yapilir. Soguk dizinde kapsam ilk aramada ~%10'dur ve
~10 aramada tamamlanir.

ponytail: store-detail'i basarisiz/bos donen magaza dizine girmez, her
aramada yeniden denenir (negatif cache yok). Kapali magaza kalabalik hale
gelirse "olu kayit" isareti eklenebilir.
"""

import json
import math
import os
import random
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests as _requests

from config import CACHE_DIR, CITY_ALIASES, CITY_COORDS
from utils import request_json
from providers.common import matches_query, normalize_text as _normalize_text, to_float as _to_float

TG_API_BASE = 'https://api.tiklagelsin.com'
TG_SITEMAP_URL = 'https://www.tiklagelsin.com/sitemap/sitemap/restoranlar.xml'

# 'Delivery' satis kanali (orderOperationInfos ve sepet localStorage
# anahtarinda ayni UUID gozlemlendi). Gizli degil, sitenin kendi
# frontend'inde acik.
TG_SALES_CHANNEL_ID = '09a97926-f11b-40d5-9340-92e542a9ced4'

# JS bundle'dan cikarilan sabit tenant kimligi. Gizli/ayricalikli bir
# anahtar degil - sitenin kendi frontend kodunda acik metin.
TG_TENANT_ID = '9737ce1e-8d97-431c-b884-3250781af72f'

# Iki bicim var: TAB markalari icin /restoran/{marka}/{slug}-s-{hex8}
# (orn. burger-king/prime-mall-s-6f454a53), marketplace restoranlari icin
# /restoran/{tam-isim-slug}/-s-{hex8} - ikinci segment BOS (tire ile
# basliyor, once bosluk yok). Ikinci parca bu yuzden '[^/]*' (sifir dahil).
_SITEMAP_URL_RE = re.compile(r'/restoran/([^/]+)/([^/]*-s-[a-f0-9]{8})')

_HTML_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
}

# Canli testte dogrulanan minimum calisan baslik seti (arastirma raporu
# §5.1). App-Version/Timezone/Correlation-Id/Session-Id olmadan da calisti.
_API_HEADERS_BASE = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
    'Accept-Language': 'tr-TR',
    'Tenant-Id': TG_TENANT_ID,
    'Device-Type': '2',
}

REQUEST_TIMEOUT_SECONDS = 15
DEFAULT_MAX_STORES = 300

# Sehir merkezine bu yaricap (km) icindeki magazalar dahil edilir. Istanbul
# gibi genis illerde bazi ilceler disinda kalabilir; bkz. modul basi
# ponytail notu.
_STORE_RADIUS_KM = 60

# Koordinat dizini (bkz. modul basi). Kayit: 'brand/slug' -> store-detail alanlari + 't'.
_GEO_CACHE_PATH = CACHE_DIR / 'tiklagelsin_geo.json'
_GEO_TTL_SECONDS = 7 * 24 * 3600
# store-detail yaniti magaza basina ~26 KB; dizine yalniz kullanilan alanlar yazilir.
_GEO_FIELDS = ('id', 'name', 'latitude', 'longitude', 'isActive', 'isKKTC')
# Kesif + katalog toplami yemek2.PLATFORM_TIMEOUT_SECONDS['tiklagelsin'] (90 sn)
# altinda kalmali; asilirsa timeout thread'i oldurmez, istekler arka planda surer.
_DISCOVERY_BUDGET_SECONDS = 30
_SEARCH_BUDGET_SECONDS = 70
_geo = {'entries': None}

_LAST_TIKLAGELSIN_STATUS = {
    'had_fetch_error': False,
    'sitemap_failures': 0,
    'detail_failures': 0,
    'catalog_failures': 0,
}


def _reset_tiklagelsin_status():
    _LAST_TIKLAGELSIN_STATUS['had_fetch_error'] = False
    _LAST_TIKLAGELSIN_STATUS['sitemap_failures'] = 0
    _LAST_TIKLAGELSIN_STATUS['detail_failures'] = 0
    _LAST_TIKLAGELSIN_STATUS['catalog_failures'] = 0


def _mark_sitemap_failure():
    _LAST_TIKLAGELSIN_STATUS['had_fetch_error'] = True
    _LAST_TIKLAGELSIN_STATUS['sitemap_failures'] += 1


def _mark_detail_failure():
    _LAST_TIKLAGELSIN_STATUS['had_fetch_error'] = True
    _LAST_TIKLAGELSIN_STATUS['detail_failures'] += 1


def _mark_catalog_failure():
    _LAST_TIKLAGELSIN_STATUS['had_fetch_error'] = True
    _LAST_TIKLAGELSIN_STATUS['catalog_failures'] += 1


def get_last_tiklagelsin_status():
    return dict(_LAST_TIKLAGELSIN_STATUS)


# Token sureci boyunca degismez (JWT ~1 yil gecerli); modul-duzeyinde
# bir kez alinip bellekte tutulur.
_token_cache = {'token': None}


def _get_public_token():
    if _token_cache['token']:
        return _token_cache['token']
    headers = dict(_API_HEADERS_BASE)
    body = {'deviceUniqueId': str(uuid.uuid4())}
    data = request_json(
        'POST',
        f'{TG_API_BASE}/tg/user/api/v1/auth/generate-public-token',
        json_body=body,
        headers=headers,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    token = (data or {}).get('data', {}).get('token') if isinstance(data, dict) else None
    if not token:
        raise ValueError('public token alinamadi')
    _token_cache['token'] = token
    return token


def _auth_headers():
    headers = dict(_API_HEADERS_BASE)
    headers['Authorization'] = f'Bearer {_get_public_token()}'
    return headers


def _haversine_km(lat1, lng1, lat2, lng2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


_sitemap_cache = {'pairs': None}


def _get_sitemap_pairs():
    """(marka, slug) ciftlerini sitemap'ten ceker. Surec omru boyunca
    bir kez cekilir; 3839 kayit ~766 KB, her aramada yeniden cekmeye
    degmez."""
    if _sitemap_cache['pairs'] is not None:
        return _sitemap_cache['pairs']

    try:
        r = _requests.get(TG_SITEMAP_URL, headers=_HTML_HEADERS, timeout=30)
        r.raise_for_status()
    except (_requests.RequestException, ValueError) as e:
        print(f'  [TiklaGelsin] Sitemap hatasi: {e}')
        _mark_sitemap_failure()
        return []

    urls = re.findall(r'<loc>([^<]+)</loc>', r.text)
    pairs = []
    for url in urls:
        m = _SITEMAP_URL_RE.search(url)
        if m:
            pairs.append((m.group(1), m.group(2)))

    if not pairs:
        _mark_sitemap_failure()
        print('  [TiklaGelsin] Sitemap 0 magaza dondu (bloklanmis olabilir)')
        return []

    _sitemap_cache['pairs'] = pairs
    print(f'  [TiklaGelsin] Sitemap: {len(pairs)} magaza kodu')
    return pairs


def _fetch_store_detail(brand, slug):
    # Govde alani buyuk L ile 'Latitude', kucuk l ile 'longitude' - Migros
    # veya Trendyol semasi degil, dogrudan Tıkla Gelsin frontend'inden.
    body = {
        'slug': f'{brand}/{slug}',
        'salesChannelId': TG_SALES_CHANNEL_ID,
        'Latitude': 0,
        'longitude': 0,
    }
    try:
        data = request_json(
            'POST',
            f'{TG_API_BASE}/tg/merchant/api/v1/store/store-detail',
            json_body=body,
            headers=_auth_headers(),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except (_requests.RequestException, ValueError) as e:
        _mark_detail_failure()
        return None
    return data.get('data') if isinstance(data, dict) else None


def _fetch_store_catalog(store_id):
    params = {
        'storeId': store_id,
        'salesChannelId': TG_SALES_CHANNEL_ID,
        'latitude': 0,
        'longitude': 0,
        'brandId': '',
    }
    try:
        data = request_json(
            'GET',
            f'{TG_API_BASE}/tg/merchant/api/v1/product/get-store-catalog',
            params=params,
            headers=_auth_headers(),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except (_requests.RequestException, ValueError) as e:
        # Katalogu olmayan magaza (sitemap'te var, menusu yok) veri eksigi
        # degil; hata sayilirsa uyari her aramada yanar.
        response = getattr(e, 'response', None)
        if response is not None and response.status_code == 400 and 'StoreCatalogNotFound' in response.text:
            return None
        _mark_catalog_failure()
        return None
    return data.get('data') if isinstance(data, dict) else None


def _iter_catalog_products(catalog):
    if not isinstance(catalog, dict):
        return
    for channel in catalog.get('categoriesBasedOnSalesChannel') or []:
        for category in channel.get('categories') or []:
            cat_name = category.get('name', '')
            for product in category.get('products') or []:
                yield cat_name, product


def _matches_query(query, name):
    # AND + min 3 harf + esanlamli acik: menu adlari uzun/tanimlayici
    # ("Whopper® Menü") ve fast-food esanlamlarinin (burger/hamburger,
    # tavuk/chicken, patates/fries, doner/durum) tam bu katalog icin
    # uygun oldugu dogrulandi. Getir ile ayni min_token_len.
    return matches_query(query, name, mode='and', min_token_len=3, use_synonyms=True)


def _parse_product(store, category_name, product, store_url):
    price = _to_float(product.get('price'))
    discounted_raw = product.get('discountedPrice')
    discounted = _to_float(discounted_raw) if discounted_raw else 0.0
    if discounted and discounted >= price:
        discounted = 0.0
    return {
        'site': 'Tıkla Gelsin',
        'store_title': store.get('name') or '',
        'store_id': store.get('id'),
        'product_name': product.get('name', ''),
        'product_id': product.get('productId'),
        'category': category_name,
        'price': price,
        'discounted': discounted,
        'currency': 'TRY',
        'price_unit': 'major',  # bkz. arastirma raporu §4 - kesin, tahmine birakilmadi
        'in_stock': bool(store.get('isActive', True)),
        'image_url': product.get('imageUri') or product.get('imageBlobUri') or '',
        'store_url': store_url,
        'result_url': store_url,
        'source_type': 'menu_item',
        'store_lat': store.get('latitude'),
        'store_lon': store.get('longitude'),
    }


def _geo_entries():
    if _geo['entries'] is None:
        try:
            data = json.loads(_GEO_CACHE_PATH.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            data = {}
        _geo['entries'] = data if isinstance(data, dict) else {}
    return _geo['entries']


def _save_geo():
    try:
        _GEO_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = _GEO_CACHE_PATH.with_suffix('.tmp')
        tmp.write_text(json.dumps(_geo_entries(), ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, _GEO_CACHE_PATH)
    except OSError as e:
        print(f'  [TiklaGelsin] Koordinat dizini yazilamadi: {e}')


def _is_fresh(entry, now):
    return isinstance(entry, dict) and now - entry.get('t', 0) < _GEO_TTL_SECONDS


def _index_pair(brand, slug, deadline):
    if time.monotonic() >= deadline:
        return None
    detail = _fetch_store_detail(brand, slug)
    if detail:
        entry = {k: detail[k] for k in _GEO_FIELDS if k in detail}
        entry['t'] = time.time()
        _geo_entries()[f'{brand}/{slug}'] = entry
    return None


def _search_store(key, entry, query, deadline):
    if time.monotonic() >= deadline:
        return []
    catalog = _fetch_store_catalog(entry.get('id'))
    if not catalog:
        return []
    store_url = f'https://www.tiklagelsin.com/restoran/{key}'
    return [
        _parse_product(entry, cat_name, product, store_url)
        for cat_name, product in _iter_catalog_products(catalog)
        if _matches_query(query, product.get('name', ''))
    ]


def _run_parallel(fn, items):
    out = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(fn, *item) for item in items]
        for future in as_completed(futures):
            try:
                out.extend(future.result() or [])
            except Exception as e:
                print(f'  [TiklaGelsin] Paralel islem hatasi: {e}')
    return out


def search_dish_in_city_tiklagelsin(
    city_slug, query, max_stores=DEFAULT_MAX_STORES, user_lat=None, user_lon=None
):
    _reset_tiklagelsin_status()

    city_key = _normalize_text(city_slug)
    city_key = CITY_ALIASES.get(city_key, city_key)
    city_coords = CITY_COORDS.get(city_key)
    if not city_coords:
        return []

    # Kullanici gercek konumu varsa tarama merkezi olarak onu kullan,
    # yoksa sehir merkezine dus (eski davranis).
    search_center = (
        {'lat': user_lat, 'lng': user_lon}
        if user_lat is not None and user_lon is not None
        else city_coords
    )

    pairs = list(_get_sitemap_pairs())
    if not pairs:
        return []

    start = time.monotonic()
    now = time.time()
    index = _geo_entries()

    # Adim 2: koordinati bilinmeyen magazalardan max_stores tanesini indeksle.
    random.shuffle(pairs)
    todo = [(b, s) for b, s in pairs if not _is_fresh(index.get(f'{b}/{s}'), now)][:max_stores]
    if todo:
        discovery_deadline = start + _DISCOVERY_BUDGET_SECONDS
        _run_parallel(lambda b, s: _index_pair(b, s, discovery_deadline), todo)
        _save_geo()

    # Sehir filtresi dizinden: en yakin max_stores magaza.
    in_city = []
    for b, s in pairs:
        entry = index.get(f'{b}/{s}')
        if not _is_fresh(entry, now) or entry.get('isKKTC'):
            continue
        lat, lng = entry.get('latitude'), entry.get('longitude')
        if lat is None or lng is None:
            continue
        dist = _haversine_km(search_center['lat'], search_center['lng'], lat, lng)
        if dist <= _STORE_RADIUS_KM:
            in_city.append((dist, f'{b}/{s}', entry))
    in_city.sort(key=lambda item: item[0])

    # Adim 3: katalog + eslestirme.
    search_deadline = start + _SEARCH_BUDGET_SECONDS
    return _run_parallel(
        lambda key, entry: _search_store(key, entry, query, search_deadline),
        [(key, entry) for _, key, entry in in_city[:max_stores]],
    )
