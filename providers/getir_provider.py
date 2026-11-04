import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from config import CITY_COORDS as COMMON_CITY_COORDS, CITY_ALIASES
from utils import request_json
from providers.common import (
    matches_query,
    normalize_text as _normalize_text,
    to_float as _to_float,
)

GETIR_FOOD_BASE_URL = 'https://food-client-api-gateway.getirapi.com'

GETIR_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
    'language': 'tr',
}

REQUEST_TIMEOUT_SECONDS = 20
REQUEST_RETRIES = 1

# Migros provider'indaki _LAST_MIGROS_STATUS deseninin ayni. Hatalar
# eskiden sadece print() ile konsola yaziliyordu, cagirana hic yansimiyordu;
# yemek_mobil/service.py "Migros tarafinda eksik veri olabilir" uyarisini
# uretebiliyordu ama Getir icin karsiligi yoktu.
_LAST_GETIR_STATUS = {
    'had_fetch_error': False,
    'restaurant_list_failures': 0,
    'detail_failures': 0,
}


def _reset_getir_status():
    _LAST_GETIR_STATUS['had_fetch_error'] = False
    _LAST_GETIR_STATUS['restaurant_list_failures'] = 0
    _LAST_GETIR_STATUS['detail_failures'] = 0


def _mark_restaurant_list_failure():
    _LAST_GETIR_STATUS['had_fetch_error'] = True
    _LAST_GETIR_STATUS['restaurant_list_failures'] += 1


def _mark_detail_failure():
    _LAST_GETIR_STATUS['had_fetch_error'] = True
    _LAST_GETIR_STATUS['detail_failures'] += 1


def get_last_getir_status():
    return dict(_LAST_GETIR_STATUS)

GETIR_CITY_COORDS = {
    slug: {'lat': coords['lat'], 'lon': coords['lng']}
    for slug, coords in COMMON_CITY_COORDS.items()
}

GETIR_SEARCH_POINTS = {
    'istanbul': [
        {'lat': 41.0082, 'lon': 28.9784},
        {'lat': 40.9917, 'lon': 29.0277},
        {'lat': 41.0422, 'lon': 29.0083},
        {'lat': 41.0220, 'lon': 29.1244},
        {'lat': 40.9769, 'lon': 29.1055},
        {'lat': 40.9869, 'lon': 28.8722},
    ],
    'ankara': [
        {'lat': 39.9334, 'lon': 32.8597},
        {'lat': 39.9208, 'lon': 32.8541},
        {'lat': 39.9674, 'lon': 32.8605},
    ],
    'izmir': [
        {'lat': 38.4192, 'lon': 27.1287},
        {'lat': 38.4352, 'lon': 27.1434},
        {'lat': 38.4622, 'lon': 27.2165},
    ],
}



def _extract_image_url(*objs):
    for obj in objs:
        if not isinstance(obj, dict):
            continue
        for key in (
            'fullScreenImageURL', 'imageUrl', 'imageURL', 'image_url', 'image', 'imagePath', 'imagePathUrl',
            'pictureUrl', 'picture', 'thumbnail', 'thumbnailUrl', 'thumbUrl', 'logo', 'logoUrl',
            'coverImage', 'coverImageUrl', 'iconUrl'
        ):
            val = obj.get(key)
            if isinstance(val, str) and val:
                if val.startswith('//'):
                    return 'https:' + val
                return val
            if isinstance(val, dict):
                inner = (
                    val.get('url') or val.get('imageUrl') or val.get('imageURL')
                    or val.get('PRODUCT_LIST') or val.get('PRODUCT_DETAIL')
                    or val.get('PRODUCT_HD') or val.get('CART')
                    or next((v for v in val.values() if isinstance(v, str) and v), None)
                )
                if isinstance(inner, str) and inner:
                    return inner
        for key in ('images', 'imageList', 'pictures', 'thumbnails'):
            val = obj.get(key)
            if isinstance(val, list) and val:
                first = val[0]
                if isinstance(first, str) and first:
                    return first
                if isinstance(first, dict):
                    inner = (
                        first.get('url') or first.get('fullScreenImageURL') or first.get('imageUrl') or first.get('imageURL')
                        or first.get('PRODUCT_LIST') or first.get('PRODUCT_DETAIL')
                        or next((v for v in first.values() if isinstance(v, str) and v), None)
                    )
                    if isinstance(inner, str) and inner:
                        return inner
    return ''


def _extract_product_image_url(product):
    url = _extract_image_url(product)
    lower = url.lower()
    if '/restaurants/' in lower:
        return ''
    return url


def _extract_restaurant_image_url(restaurant):
    return _extract_image_url(restaurant)


def _build_store_url(restaurant):
    if not isinstance(restaurant, dict):
        return ''
    slug = restaurant.get('slug')
    if isinstance(slug, str) and slug:
        return f'https://getir.com/yemek/restoran/{slug}/'
    return ''


def _matches_query(query, name):
    # Getir AND mantigi kullanir ve 3 harften kisa tokenlari yok sayar.
    return matches_query(query, name, mode='and', min_token_len=3)
def _request_json(method, url, params=None, timeout=REQUEST_TIMEOUT_SECONDS, retries=REQUEST_RETRIES):
    last_error = None
    for attempt in range(retries + 1):
        try:
            return request_json(
                method,
                url,
                params=params,
                headers=GETIR_HEADERS,
                timeout=timeout,
            )
        except (requests.RequestException, ValueError) as e:
            last_error = e
            if attempt < retries:
                time.sleep(0.3 * (attempt + 1))
    raise last_error


def _resolve_coords(city_slug):
    city_key = _normalize_text(city_slug)
    city_key = CITY_ALIASES.get(city_key, city_key)
    return GETIR_CITY_COORDS.get(city_key, {'lat': 41.0082, 'lon': 28.9784})


def _candidate_coords(city_slug):
    city_key = _normalize_text(city_slug)
    city_key = CITY_ALIASES.get(city_key, city_key)
    points = GETIR_SEARCH_POINTS.get(city_key)
    if points:
        return points
    return [_resolve_coords(city_key)]


def get_restaurants(lat, lon, skip=0, limit=20):
    url = f'{GETIR_FOOD_BASE_URL}/restaurants'
    params = {
        'lat': lat,
        'lon': lon,
        'skip': skip,
        'limit': limit,
    }
    return _request_json('GET', url, params=params)


def get_restaurant_detail(restaurant_id):
    url = f'{GETIR_FOOD_BASE_URL}/restaurants/{restaurant_id}'
    return _request_json('GET', url)


def _iter_products(detail_json):
    data = detail_json.get('data', {}) if isinstance(detail_json, dict) else {}
    if not isinstance(data, dict):
        return

    category_lists = []
    for key in ('productCategories', 'categories', 'menuCategories'):
        value = data.get(key)
        if isinstance(value, list):
            category_lists.append(value)

    menu = data.get('menu')
    if isinstance(menu, dict):
        for key in ('categories', 'productCategories', 'menuCategories'):
            value = menu.get(key)
            if isinstance(value, list):
                category_lists.append(value)

    for categories in category_lists:
        for category in categories or []:
            if not isinstance(category, dict):
                continue
            category_name = category.get('name') or category.get('title') or ''
            for product_key in ('products', 'items', 'productList'):
                products = category.get(product_key)
                if not isinstance(products, list):
                    continue
                for product in products:
                    if isinstance(product, dict):
                        yield category_name, product
                break


def _to_minor_unit(value):
    number = _to_float(value)
    if number <= 0:
        return 0

    # Values 3000-200000 are likely kurus (e.g., 34500 kurus = 345 TL)
    # Values < 3000 are likely TL (e.g., 14.5 TL)
    if float(number).is_integer() and 3000 <= number <= 200000:
        return int(number)  # kurus olarak döndür

    # TL cinsinden, kuruşa çevir
    return int(round(number * 100))


def _extract_price_minor(product):
    for key in ('price', 'listedPrice', 'unitPrice'):
        if product.get(key) is not None:
            minor = _to_minor_unit(product.get(key))
            if minor > 0:
                return minor
    return 0


def _extract_discounted_minor(product, price_minor):
    candidates = [
        product.get('discountedPrice'),
        product.get('discounted'),
        product.get('campaignPrice'),
        product.get('salePrice'),
    ]

    for value in candidates:
        if value is None:
            continue
        candidate = _to_minor_unit(value)
        if candidate <= 0:
            continue
        if price_minor > 0 and candidate >= price_minor:
            continue
        return candidate
    return None


def _extract_stock(product):
    if product.get('isAvailable') is not None:
        return bool(product.get('isAvailable'))
    if product.get('outOfStock') is not None:
        return not bool(product.get('outOfStock'))
    if product.get('stockStatus') is not None:
        return str(product.get('stockStatus')).lower() not in ('out_of_stock', 'outofstock', '0', 'false')
    return True


def _dedupe_results(results):
    deduped = []
    seen_keys = set()
    for item in results:
        key = (
            item.get('site', ''),
            item.get('store_id'),
            item.get('product_id'),
            item.get('product_name', ''),
            item.get('price', 0),
            item.get('discounted', None),
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(item)
    return deduped


def _payload_error(payload):
    result = payload.get('result') if isinstance(payload, dict) else None
    return result.get('error') if isinstance(result, dict) else None


def _extract_restaurant_items(payload):
    if not isinstance(payload, dict):
        return []

    candidates = []

    data = payload.get('data')
    if isinstance(data, dict):
        for key in ('items', 'restaurants', 'results'):
            value = data.get(key)
            if isinstance(value, list):
                candidates.append(value)
    elif isinstance(data, list):
        candidates.append(data)

    for key in ('items', 'restaurants', 'results'):
        value = payload.get(key)
        if isinstance(value, list):
            candidates.append(value)

    for items in candidates:
        normalized = [item for item in items if isinstance(item, dict)]
        if normalized:
            return normalized

    return []

def search_getir_by_coords(lat, lon, query, max_stores=300):
    results = []
    restaurants = []
    seen = 0
    limit = 20

    while seen < max_stores:
        try:
            payload = get_restaurants(lat, lon, skip=seen, limit=min(limit, max_stores - seen))
        except (requests.RequestException, ValueError) as e:
            print(f"    [WARN] Getir restoran listesi alinamadi: {e}")
            _mark_restaurant_list_failure()
            break

        items = _extract_restaurant_items(payload)
        if not items:
            # Bos sayfa tek basina failure degil (sayfalama sonu ile ayirt
            # edilemez). Ama API acikca result.error donduruyorsa (hizmet
            # disi bolge, canli dogrulandi 2026-11-04) bu sessiz kalmamali.
            api_error = _payload_error(payload)
            if api_error:
                print(f"    [WARN] Getir API hatasi: {api_error}")
                _mark_restaurant_list_failure()
            else:
                print(f"    [DEBUG] Getir API response: {str(payload)[:200]}...")
            break

        restaurants.extend(items)
        seen += len(items)
        if len(items) < limit:
            break

    def fetch_and_match(restaurant):
        restaurant_id = restaurant.get('id') or restaurant.get('_id') or restaurant.get('restaurantId')
        restaurant_name = restaurant.get('name', 'Bilinmiyor')
        restaurant_image_url = _extract_restaurant_image_url(restaurant)
        store_url = _build_store_url(restaurant)
        if not restaurant_id:
            return []

        try:
            detail = get_restaurant_detail(restaurant_id)
        except (requests.RequestException, ValueError) as e:
            print(f"    [WARN] Getir restoran detayi alinamadi ({restaurant_id}): {e}")
            _mark_detail_failure()
            return []

        matched = []
        for category_name, product in _iter_products(detail):
            product_name = product.get('name', '')
            if not _matches_query(query, product_name):
                continue

            price_minor = _extract_price_minor(product)
            discounted_minor = _extract_discounted_minor(product, price_minor)

            matched.append({
                'site': 'Getir Yemek',
                'store_title': restaurant_name,
                'store_id': restaurant_id,
                'product_name': product_name,
                'product_id': product.get('id') or product.get('productId'),
                'category': category_name,
                'price': price_minor,
                'discounted': discounted_minor,
                'currency': 'TRY',
                'price_unit': 'minor',
                'in_stock': _extract_stock(product),
                'image_url': _extract_product_image_url(product) or restaurant_image_url,
                'store_url': store_url,
                'result_url': store_url,
                'source_type': 'menu_item',
            })
        return matched

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(fetch_and_match, restaurant) for restaurant in restaurants]
        for future in as_completed(futures):
            try:
                results.extend(future.result())
            except Exception as e:
                print(f"    [WARN] Getir paralel islem hatasi: {e}")
                _mark_detail_failure()
                continue

    return _dedupe_results(results)


def search_dish_in_city_getir(city_slug, query, max_stores=300):
    _reset_getir_status()
    all_results = []
    for coords in _candidate_coords(city_slug):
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


