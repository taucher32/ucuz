import requests
from requests import RequestException
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from utils import request_json
from providers.common import (
    matches_query,
    normalize_price_major as _normalize_price_major,
    normalize_text as _normalize_text,
    to_float as _to_float,
)


# Fallback city list in case API doesn't work
MIGROS_CITY_FALLBACK = [
    {'id': 34, 'name': 'Istanbul', 'nameLower': 'istanbul'},
    {'id': 6, 'name': 'Ankara', 'nameLower': 'ankara'},
    {'id': 35, 'name': 'Izmir', 'nameLower': 'izmir'},
    {'id': 16, 'name': 'Bursa', 'nameLower': 'bursa'},
    {'id': 7, 'name': 'Antalya', 'nameLower': 'antalya'},
    {'id': 1, 'name': 'Adana', 'nameLower': 'adana'},
    {'id': 42, 'name': 'Konya', 'nameLower': 'konya'},
    {'id': 27, 'name': 'Gaziantep', 'nameLower': 'gaziantep'},
    {'id': 33, 'name': 'Mersin', 'nameLower': 'mersin'},
    {'id': 55, 'name': 'Samsun', 'nameLower': 'samsun'},
    {'id': 32, 'name': 'Isparta', 'nameLower': 'ısparta'},
    {'id': 38, 'name': 'Kayseri', 'nameLower': 'kayseri'},
    {'id': 26, 'name': 'Eskisehir', 'nameLower': 'eskisehir'},
    {'id': 21, 'name': 'Diyarbakir', 'nameLower': 'diyarbakir'},
    {'id': 63, 'name': 'Sanliurfa', 'nameLower': 'sanliurfa'},
    {'id': 44, 'name': 'Malatya', 'nameLower': 'malatya'},
    {'id': 23, 'name': 'Elazig', 'nameLower': 'elazig'},
    {'id': 61, 'name': 'Trabzon', 'nameLower': 'trabzon'},
    {'id': 20, 'name': 'Denizli', 'nameLower': 'denizli'},
    {'id': 45, 'name': 'Manisa', 'nameLower': 'manisa'},
    {'id': 54, 'name': 'Sakarya', 'nameLower': 'sakarya'},
    {'id': 10, 'name': 'Balikesir', 'nameLower': 'balikesir'},
    {'id': 59, 'name': 'Tekirdag', 'nameLower': 'tekirdag'},
    {'id': 9, 'name': 'Aydin', 'nameLower': 'aydin'},
    {'id': 48, 'name': 'Mugla', 'nameLower': 'mugla'},
]


MIGROS_MAX_MATCH_PER_STORE = 5
MIGROS_STORE_SEARCH_URLS = [
    'https://www.migros.com.tr/rest/food-bff/yemek/api/search/stores',
    'https://www.migros.com.tr/rest/delivery-bff/yemek/api/search/stores',
]

_LAST_MIGROS_STATUS = {
    'had_fetch_error': False,
    'store_fetch_failures': 0,
    'menu_fetch_failures': 0,
}


def _reset_migros_status():
    _LAST_MIGROS_STATUS['had_fetch_error'] = False
    _LAST_MIGROS_STATUS['store_fetch_failures'] = 0
    _LAST_MIGROS_STATUS['menu_fetch_failures'] = 0


def _mark_store_fetch_failure():
    _LAST_MIGROS_STATUS['had_fetch_error'] = True
    _LAST_MIGROS_STATUS['store_fetch_failures'] += 1


def _mark_menu_fetch_failure():
    _LAST_MIGROS_STATUS['had_fetch_error'] = True
    _LAST_MIGROS_STATUS['menu_fetch_failures'] += 1


def get_last_migros_status():
    return dict(_LAST_MIGROS_STATUS)


def get_city_list():
    url = 'https://www.migros.com.tr/rest/delivery-bff/yemek/locations/cities'
    headers = {'User-Agent': 'Mozilla/5.0'}
    try:
        data = request_json('GET', url, headers=headers, timeout=10)
        if data and isinstance(data, list) and len(data) > 0:
            print(f"Migros API'den {len(data)} sehir alindi")
            return data
    except (RequestException, ValueError) as e:
        print(f"Migros API hatasi, fallback kullaniliyor: {e}")

    print('    (Fallback city list kullaniliyor)')
    return MIGROS_CITY_FALLBACK


def get_stores_for_city(city_id, page=1, page_size=50):
    headers = {'User-Agent': 'Mozilla/5.0', 'Content-Type': 'application/json'}
    payloads = [
        {'cityIds': [city_id], 'pageNumber': page, 'pageSize': page_size},
        {'cityId': city_id, 'pageNumber': page, 'pageSize': page_size},
        {'cityIds': [city_id], 'page': page, 'size': page_size},
        {'cityIds': [city_id], 'page': page, 'pageSize': page_size},
        {'cityId': city_id, 'page': page, 'size': page_size},
    ]
    last_error = None
    for url in MIGROS_STORE_SEARCH_URLS:
        for payload in payloads:
            try:
                data = request_json('POST', url, json_body=payload, headers=headers, timeout=15)
                if isinstance(data, dict):
                    stores = _extract_stores(data)
                    if stores or data:
                        return data
            except (RequestException, ValueError) as e:
                last_error = e
    if last_error:
        raise last_error
    return {}


def get_store_menu_by_pretty(pretty):
    base = 'https://www.migros.com.tr/rest/food-bff/yemek/api/stores/'
    url = base + pretty
    headers = {'User-Agent': 'Mozilla/5.0'}
    return request_json('GET', url, headers=headers, timeout=15)


def _extract_image_url(*objs):
    for obj in objs:
        if not isinstance(obj, dict):
            continue
        for key in (
            'fullScreenImageURL', 'imageUrl', 'imageURL', 'image_url', 'image', 'imagePath', 'imagePathUrl',
            'pictureUrl', 'picture', 'thumbnail', 'thumbnailUrl', 'thumbUrl', 'logo', 'logoUrl',
            'coverImage', 'coverImageUrl', 'fullScreenImageURL', 'iconUrl'
        ):
            val = obj.get(key)
            if isinstance(val, str) and val:
                if val.startswith('//'):
                    return 'https:' + val
                return val
            if isinstance(val, dict):
                inner = (
                    val.get('url') or val.get('imageUrl') or val.get('imageURL')
                    or val.get('PRODUCT_HD') or val.get('PRODUCT_DETAIL')
                    or val.get('PRODUCT_LIST') or val.get('CART')
                    or next((v for v in val.values() if isinstance(v, str) and v), None)
                )
                if isinstance(inner, str) and inner:
                    return inner
        image_variants = obj.get('imageUrls')
        if isinstance(image_variants, dict):
            for key in ('PRODUCT_HD', 'PRODUCT_DETAIL', 'PRODUCT_LIST', 'CART', 'url', 'imageUrl'):
                val = image_variants.get(key)
                if isinstance(val, str) and val:
                    return val
        images = obj.get('images')
        if isinstance(images, dict):
            for group_key in ('coverPhotoUrls', 'logoUrls'):
                group = images.get(group_key)
                if not isinstance(group, dict):
                    continue
                for key in (
                    'COVER_PHOTO_HD',
                    'STORE_COVER_PHOTO',
                    'COVER_PHOTO_WEB_HOME_PAGE',
                    'STORE_GROUP_LOGO',
                    'url',
                    'imageUrl',
                ):
                    val = group.get(key)
                    if isinstance(val, str) and val:
                        return val
                fallback = next((v for v in group.values() if isinstance(v, str) and v), None)
                if isinstance(fallback, str) and fallback:
                    return fallback
        for key in ('images', 'imageList', 'pictures', 'thumbnails'):
            val = obj.get(key)
            if isinstance(val, list) and val:
                first = val[0]
                if isinstance(first, str) and first:
                    return first
                if isinstance(first, dict):
                    inner = (
                        first.get('url') or first.get('imageUrl') or first.get('imageURL')
                        or first.get('PRODUCT_LIST') or first.get('PRODUCT_DETAIL')
                        or next((v for v in first.values() if isinstance(v, str) and v), None)
                    )
                    if isinstance(inner, str) and inner:
                        return inner
    return ''


def _extract_store_image_url(store):
    if not isinstance(store, dict):
        return ''

    images = store.get('images')
    if isinstance(images, dict):
        cover_urls = images.get('coverPhotoUrls')
        if isinstance(cover_urls, dict):
            for key in ('COVER_PHOTO_HD', 'STORE_COVER_PHOTO', 'COVER_PHOTO_WEB_HOME_PAGE'):
                val = cover_urls.get(key)
                if isinstance(val, str) and val:
                    return val

    for key in ('coverImageUrl', 'coverImage'):
        val = store.get(key)
        if isinstance(val, str) and val:
            return val

    return _extract_image_url(store)


def _extract_product_image_url(item, product, store=None):
    preferred = _extract_image_url(item, product)
    if preferred and '/logo/' not in preferred.lower():
        return preferred

    fallback = _extract_image_url(product, item)
    if fallback and '/logo/' not in fallback.lower():
        return fallback

    store_cover = (
        _extract_store_image_url(store or {})
        or _extract_store_image_url(item.get('store') or {})
        or _extract_store_image_url(product.get('store') or {})
    )
    if store_cover:
        return store_cover

    return preferred or fallback



def _matches_query(query, name):
    # Migros tek basina OR mantigi kullanir: token gruplarindan biri yeterli.
    return matches_query(query, name, mode='or')


def _extract_stores(payload):
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    stores = payload.get('stores')
    if isinstance(stores, list):
        return stores
    data = payload.get('data')
    if isinstance(data, dict):
        for key in ('stores', 'items', 'results'):
            value = data.get(key)
            if isinstance(value, list):
                return value
    for key in ('items', 'results'):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    pagination = payload.get('pagination')
    if isinstance(pagination, dict):
        for key in ('stores', 'items', 'results'):
            value = pagination.get(key)
            if isinstance(value, list):
                return value
    return []


def _extract_page_count(payload):
    if not isinstance(payload, dict):
        return 1
    for key in ('pageCount', 'totalPages'):
        value = payload.get(key)
        if isinstance(value, int) and value > 0:
            return value
    data = payload.get('data')
    if isinstance(data, dict):
        for key in ('pageCount', 'totalPages'):
            value = data.get(key)
            if isinstance(value, int) and value > 0:
                return value
        pagination = data.get('pagination')
        if isinstance(pagination, dict):
            for key in ('pageCount', 'totalPages'):
                value = pagination.get(key)
                if isinstance(value, int) and value > 0:
                    return value
    pagination = payload.get('pagination')
    if isinstance(pagination, dict):
        for key in ('pageCount', 'totalPages'):
            value = pagination.get(key)
            if isinstance(value, int) and value > 0:
                return value
    return 1


def _get_store_identity(store):
    pretty = (
        store.get('prettyNameUrl')
        or store.get('prettyName')
        or store.get('slug')
        or store.get('storeSlug')
    )
    title = store.get('title') or store.get('name') or 'Bilinmiyor'
    store_id = store.get('id') or store.get('storeId')
    return pretty, title, store_id


def _build_store_url(store):
    pretty, _, _ = _get_store_identity(store)
    if pretty:
        return f'https://www.migros.com.tr/yemek/{pretty}'
    return ''


def _get_store_menu(store):
    pretty, _, store_id = _get_store_identity(store)
    if not pretty:
        # Sayisal store_id ile aynı endpoint'e dusmuyoruz: endpoint prettyName
        # desenini ('xxx-st-hex') zorunlu kilar, cikplak sayisal ID her zaman
        # 422 doner (dogrulandi 2026-08-16, canli test: govde "prettyName:
        # '...' ile eslesmeli"). Eskiden bu bir "fallback" olarak deneniyordu;
        # yapisal olarak asla basarili olamayacagi icin garantili ikinci bir
        # basarisiz istek ve mukerrer hata sayimi uretiyordu.
        _mark_menu_fetch_failure()
        print(f"    [WARN] Migros menu getirilemedi (store_id={store_id}, pretty yok)")
        return {}
    try:
        return get_store_menu_by_pretty(pretty)
    except (RequestException, ValueError) as e:
        _mark_menu_fetch_failure()
        print(f"    [WARN] Migros menu getirilemedi ({pretty}): {e}")
        return {}


def _iter_menu_items(menu_json):
    if not isinstance(menu_json, dict):
        return
    menu = menu_json.get('menuBasicInfoDTO') or {}
    if not menu and isinstance(menu_json.get('data'), dict):
        menu = menu_json['data'].get('menuBasicInfoDTO') or {}

    sections = menu.get('menuHeaders')
    if not sections:
        sections = menu.get('menuCategories') or menu.get('categories') or []
    if not isinstance(sections, list):
        sections = []

    for section in sections:
        section_name = section.get('name') or section.get('title') or section.get('header') or ''
        items = section.get('menuItems') or section.get('items') or section.get('products') or []
        for item in items:
            yield section_name, item


def _extract_stock(item, product):
    if item.get('isAvailable') is not None:
        return bool(item.get('isAvailable'))
    if product.get('isAvailable') is not None:
        return bool(product.get('isAvailable'))
    if item.get('outOfStock') is not None:
        return not bool(item.get('outOfStock'))
    if product.get('outOfStock') is not None:
        return not bool(product.get('outOfStock'))
    return True


def _build_result(store, section_name, item, product_name):
    product = item.get('product') or {}
    _, store_title, store_id = _get_store_identity(store)
    store_url = _build_store_url(store)

    price = item.get('price')
    if price is None:
        price = product.get('price') or product.get('salePrice') or 0

    discounted = item.get('discountedPrice')
    if discounted is None:
        discounted = product.get('discountedPrice') or product.get('salePrice')

    # Fiyatları normalize et (kuruş -> TL)
    price = _normalize_price_major(price)
    discounted = _normalize_price_major(discounted) if discounted else None

    price_num = _to_float(price)
    discounted_num = _to_float(discounted)
    if discounted_num <= 0 or (price_num > 0 and discounted_num >= price_num):
        discounted = None

    return {
        'site': 'Migros Yemek',
        'store_title': store_title,
        'store_id': store_id,
        'store_slug': store.get('prettyNameUrl') or store.get('prettyName') or store.get('slug') or store.get('storeSlug'),
        'product_name': product_name,
        'product_id': item.get('id') or product.get('id') or product.get('productId'),
        'category': section_name or product.get('categoryName') or '',
        'price': price,
        'discounted': discounted,
        'currency': 'TRY',
        'price_unit': 'major',
        'in_stock': _extract_stock(item, product),
        'image_url': _extract_product_image_url(item, product, store),
        'store_url': store_url,
        'result_url': store_url,
        'source_type': 'menu_item',
    }


def _dedupe_results(results):
    deduped = []
    seen = set()
    for item in results:
        key = (
            item.get('store_id') or item.get('store_slug') or item.get('store_title'),
            item.get('product_id') or item.get('product_name'),
            item.get('price'),
            item.get('discounted'),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def search_dish_in_city_migros(city_id, query, max_stores=500):
    _reset_migros_status()
    query_norm = _normalize_text(query)
    results = []
    page = 1
    per_page = 20
    seen = 0
    total_start = time.time()

    while seen < max_stores:
        page_start = time.time()
        try:
            js = get_stores_for_city(city_id, page=page, page_size=per_page)
        except (RequestException, ValueError) as e:
            _mark_store_fetch_failure()
            print(f'    [FAIL] Migros stores sayfa {page} alinamadi: {e}')
            break

        stores = _extract_stores(js)
        if not stores:
            print(f'    [WARN] Migros stores sayfa {page} bos dondu')
            break

        before_page_matches = len(results)
        for store in stores:
            menu_json = _get_store_menu(store)
            store_match_count = 0
            for section_name, item in _iter_menu_items(menu_json):
                product = item.get('product') or {}
                name = item.get('name') or product.get('name') or product.get('title') or ''
                if not name:
                    continue
                if _matches_query(query, name):
                    results.append(_build_result(store, section_name, item, name))

        page_match_count = len(results) - before_page_matches
        page_elapsed = time.time() - page_start
        print(
            f'    [OK] Migros sayfa {page}: stores={len(stores)} '
            f'match={page_match_count} sure={page_elapsed:.1f}s'
        )

        seen += len(stores)
        page += 1
        if page > _extract_page_count(js):
            break

    total_elapsed = time.time() - total_start
    results = _dedupe_results(results)
    print(
        f"    [OK] Migros ozet: taranan_magaza={seen} toplam_match={len(results)} "
        f"sure={total_elapsed:.1f}s store_fail={_LAST_MIGROS_STATUS['store_fetch_failures']} "
        f"menu_fail={_LAST_MIGROS_STATUS['menu_fetch_failures']}"
    )
    return _dedupe_results(results)


def search_store_menu_parallel(stores, query):
    query_norm = _normalize_text(query)
    results = []

    def fetch_store_menu(store):
        menu_json = _get_store_menu(store)
        local = []
        for section_name, item in _iter_menu_items(menu_json):
            product = item.get('product') or {}
            name = item.get('name') or product.get('name') or product.get('title') or ''
            if not name:
                continue
            if _matches_query(query, name):
                local.append(_build_result(store, section_name, item, name))
        return local

    with ThreadPoolExecutor(max_workers=16) as executor:
        futures = [executor.submit(fetch_store_menu, s) for s in stores]
        for future in as_completed(futures):
            try:
                results.extend(future.result())
            except Exception as e:
                print(f"    [WARN] Migros paralel menu hatasi: {e}")
                continue

    return results


def search_dish_in_city_migros_parallel(city_id, query, max_stores=500):
    _reset_migros_status()
    results = []
    page = 1
    per_page = 30
    seen = 0
    total_start = time.time()

    while seen < max_stores:
        page_start = time.time()
        try:
            js = get_stores_for_city(city_id, page=page, page_size=per_page)
        except (RequestException, ValueError) as e:
            _mark_store_fetch_failure()
            print(f'    [FAIL] Migros stores sayfa {page} alinamadi: {e}')
            break

        stores = _extract_stores(js)
        if not stores:
            print(f'    [WARN] Migros stores sayfa {page} bos dondu')
            break

        page_stores = stores[:max_stores - seen]
        before_page_matches = len(results)
        results.extend(search_store_menu_parallel(page_stores, query))
        page_match_count = len(results) - before_page_matches
        page_elapsed = time.time() - page_start
        print(
            f'    [OK] Migros paralel sayfa {page}: stores={len(page_stores)} '
            f'match={page_match_count} sure={page_elapsed:.1f}s'
        )

        seen += len(stores)
        page += 1
        if page > _extract_page_count(js):
            break

    total_elapsed = time.time() - total_start
    results = _dedupe_results(results)
    print(
        f"    [OK] Migros paralel ozet: taranan_magaza={seen} toplam_match={len(results)} "
        f"sure={total_elapsed:.1f}s store_fail={_LAST_MIGROS_STATUS['store_fetch_failures']} "
        f"menu_fail={_LAST_MIGROS_STATUS['menu_fetch_failures']}"
    )
    return results
