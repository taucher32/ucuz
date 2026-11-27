import os
import time
from urllib.parse import parse_qsl

import requests
from utils import request_json
from providers.common import (
    matches_query,
    normalize_price_major as _normalize_price_major,
    normalize_text as _normalize_text,
    to_float as _to_float,
)


TRENDYOL_COOKIES = {
    'guest-token': os.environ.get('TRENDYOL_GUEST_TOKEN', ''),
    'tgo-pid': os.environ.get('TRENDYOL_TGO_PID', ''),
    'tgo-sid': os.environ.get('TRENDYOL_TGO_SID', ''),
}

# Migros/Getir provider'larindaki _LAST_*_STATUS deseninin ayni. Eskiden
# istek hatalari yalnizca print() ile konsola yaziliyordu, cagirana hic
# yansimiyordu.
_LAST_TRENDYOL_STATUS = {
    'had_fetch_error': False,
    'restaurant_fetch_failures': 0,
}


def _reset_trendyol_status():
    _LAST_TRENDYOL_STATUS['had_fetch_error'] = False
    _LAST_TRENDYOL_STATUS['restaurant_fetch_failures'] = 0


def _mark_restaurant_fetch_failure():
    _LAST_TRENDYOL_STATUS['had_fetch_error'] = True
    _LAST_TRENDYOL_STATUS['restaurant_fetch_failures'] += 1


# yemek2.PLATFORM_TIMEOUT_SECONDS['trendyol'] (55 sn) altinda kalmali; asilirsa
# timeout thread'i oldurmez, tarama arka planda surer.
SEARCH_BUDGET_SECONDS = 40


def get_last_trendyol_status():
    return dict(_LAST_TRENDYOL_STATUS)


from config import CITY_COORDS as COMMON_CITY_COORDS


CITY_ID_OVERRIDES = {
    'istanbul': 34,    # Istanbul
    'ankara': 6,      # Ankara
    'izmir': 35,      # Izmir
    'bursa': 16,     # Bursa
    'antalya': 7,    # Antalya
    'adana': 1,       # Adana
    'konya': 42,      # Konya
    'gaziantep': 27,  # Gaziantep
    'mersin': 33,     # Mersin
    'samsun': 55,     # Samsun
    'ısparta': 32,   # Isparta
    'kayseri': 38,    # Kayseri
    'eskisehir': 26,  # Eskisehir
    'diyarbakir': 21, # Diyarbakir
    'sanliurfa': 63,  # Sanliurfa
    'malatya': 44,    # Malatya
    'elazig': 23,     # Elazig
    'trabzon': 61,    # Trabzon
    'denizli': 20,    # Denizli
    'manisa': 45,     # Manisa
    'sakarya': 54,   # Sakarya
    'balikesir': 10,  # Balikesir
    'tekirdag': 59,   # Tekirdag
    'aydin': 9,       # Aydin
    'mugla': 48,      # Mugla
}


def _build_city_maps():
    city_id_to_coords = {}
    city_id_to_slug = {}

    used_ids = set()
    next_id = 1

    for slug, coords in COMMON_CITY_COORDS.items():
        city_id = CITY_ID_OVERRIDES.get(slug)
        if city_id is None:
            while next_id in used_ids or next_id in CITY_ID_OVERRIDES.values():
                next_id += 1
            city_id = next_id
        used_ids.add(city_id)

        city_id_to_coords[city_id] = {
            'lat': coords['lat'],
            'lng': coords['lng'],
        }
        city_id_to_slug[city_id] = slug

    return city_id_to_coords, city_id_to_slug


CITY_COORDS, CITY_SLUG_BY_ID = _build_city_maps()

CITY_SEARCH_POINTS = {
    'istanbul': [
        {'lat': 41.0082, 'lng': 28.9784},
        {'lat': 40.9917, 'lng': 29.0277},
        {'lat': 41.0422, 'lng': 29.0083},
        {'lat': 41.0220, 'lng': 29.1244},
        {'lat': 41.0010, 'lng': 28.6417},
        {'lat': 41.0737, 'lng': 28.2460},
        {'lat': 41.0214, 'lng': 28.9948},
        {'lat': 40.9769, 'lng': 29.1055},
        {'lat': 40.9869, 'lng': 28.8722},
        {'lat': 41.0602, 'lng': 29.0322},
        {'lat': 40.9351, 'lng': 29.1307},
        {'lat': 40.8900, 'lng': 29.1870},
    ],
    'ankara': [
        {'lat': 39.9334, 'lng': 32.8597},
        {'lat': 39.9208, 'lng': 32.8541},
        {'lat': 39.9674, 'lng': 32.8605},
        {'lat': 39.8701, 'lng': 32.7326},
        {'lat': 39.9107, 'lng': 32.8091},
    ],
    'izmir': [
        {'lat': 38.4192, 'lng': 27.1287},
        {'lat': 38.4352, 'lng': 27.1434},
        {'lat': 38.4622, 'lng': 27.2165},
        {'lat': 38.3687, 'lng': 27.1383},
        {'lat': 38.4543, 'lng': 27.1206},
    ],
}


def _extract_image_url(*objs):
    for obj in objs:
        if not isinstance(obj, dict):
            continue
        for key in (
            'imageUrl', 'imageURL', 'image_url', 'image', 'imagePath', 'imagePathUrl',
            'pictureUrl', 'picture', 'thumbnail', 'thumbnailUrl', 'thumbUrl', 'logo', 'logoUrl',
            'coverImage', 'coverImageUrl'
        ):
            val = obj.get(key)
            if isinstance(val, str) and val:
                if val.startswith('//'):
                    return 'https:' + val
                return val
            if isinstance(val, dict):
                inner = val.get('url') or val.get('imageUrl')
                if isinstance(inner, str) and inner:
                    return inner
        for key in ('images', 'imageList', 'pictures', 'thumbnails'):
            val = obj.get(key)
            if isinstance(val, list) and val:
                first = val[0]
                if isinstance(first, str) and first:
                    return first
                if isinstance(first, dict):
                    inner = first.get('url') or first.get('imageUrl')
                    if isinstance(inner, str) and inner:
                        return inner
    return ''


def _extract_product_image_url(product, restaurant=None):
    url = _extract_image_url(product)
    lower = url.lower()
    if '/restaurant/' in lower or '/restaurants/' in lower:
        url = ''
    if url:
        return url
    if isinstance(restaurant, dict):
        return _extract_restaurant_image_url(restaurant)
    return url


def _extract_restaurant_image_url(restaurant):
    return _extract_image_url(restaurant)


def _extract_store_url(restaurant):
    if not isinstance(restaurant, dict):
        return ''
    deeplink = restaurant.get('deeplink')
    if isinstance(deeplink, str) and deeplink:
        return deeplink
    return ''


def _extract_result_url(product, restaurant):
    if isinstance(product, dict):
        deeplink = product.get('deeplink')
        if isinstance(deeplink, str) and deeplink:
            return deeplink
    return _extract_store_url(restaurant)


def _matches_query(query, name):
    # Trendyol AND mantigi kullanir ve 3 harften kisa tokenlari yok sayar.
    return matches_query(query, name, mode='and', min_token_len=3)


def _display_city_name(slug):
    normalized = _normalize_text(slug)
    lookup = {
        'istanbul': 'Istanbul',
        'ankara': 'Ankara',
        'izmir': 'Izmir',
        'bursa': 'Bursa',
        'antalya': 'Antalya',
        'adana': 'Adana',
        'konya': 'Konya',
        'gaziantep': 'Gaziantep',
        'mersin': 'Mersin',
        'samsun': 'Samsun',
        'kayseri': 'Kayseri',
        'eskisehir': 'Eskisehir',
    }
    return lookup.get(normalized, slug.title())


def get_trendyol_cities():
    cities = []
    for city_id, slug in CITY_SLUG_BY_ID.items():
        name = _display_city_name(slug)
        cities.append({'id': city_id, 'name': name, 'cityName': name})
    return cities


def get_trendyol_restaurants(lat, lng, query='', page=1, page_size=50):
    url = 'https://api.tgoapis.com/web-restaurant-apirestaurant-santral/restaurants/in/search'
    params = {
        'searchQuery': query,
        'latitude': lat,
        'longitude': lng,
        'pageSize': page_size,
        'page': page,
    }
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'application/json',
    }
    cookies = {k: v for k, v in TRENDYOL_COOKIES.items() if v}
    try:
        return request_json(
            'GET',
            url,
            params=params,
            headers=headers,
            cookies=cookies,
            timeout=15,
        )
    except (requests.RequestException, ValueError) as e:
        print(f'Trendyol hatasi: {e}')
        _mark_restaurant_fetch_failure()
        return {}


def get_trendyol_restaurants_by_coords(lat, lng, page=1, page_size=50, extra_params=None):
    """Koordinat bazli Trendyol Go restaurant aramasi.
    
    Bu endpoint, ana sehir disindaki bölgelerde de çalisir
    (örn: Bartin, Zonguldak, Karabük gibi)
    """
    url = 'https://api.tgoapis.com/web-discovery-apidiscovery-santral/restaurants/filters'
    params = {
        'latitude': lat,
        'longitude': lng,
        'page': page,
        'pageSize': page_size,
    }
    if extra_params:
        params.update(extra_params)
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'application/json',
    }
    try:
        return request_json('GET', url, params=params, headers=headers, timeout=15)
    except (requests.RequestException, ValueError) as e:
        print(f'Trendyol (coords) hatasi: {e}')
        _mark_restaurant_fetch_failure()
        return {}


def collect_all_trendyol_restaurants_by_coords(lat, lng, page_size=50, max_pages=60, deadline=None):
    restaurants = []
    seen_ids = set()
    stable_rounds = 0
    previous_total = 0
    next_params = {
        'latitude': lat,
        'longitude': lng,
        'page': 1,
        'pageSize': page_size,
    }

    for _ in range(max_pages):
        current_page = int(next_params.get('page', 1))
        current_page_size = int(next_params.get('pageSize', page_size))
        data = get_trendyol_restaurants_by_coords(
            lat,
            lng,
            page=current_page,
            page_size=current_page_size,
            extra_params=next_params,
        )
        page_restaurants = data.get('restaurants', []) if isinstance(data, dict) else []
        if not page_restaurants:
            break

        added_this_page = 0
        for restaurant in page_restaurants:
            restaurant_id = restaurant.get('id') or restaurant.get('restaurantId')
            dedupe_key = restaurant_id or f"{restaurant.get('name', '')}:{restaurant.get('kitchen', '')}"
            if dedupe_key in seen_ids:
                continue
            seen_ids.add(dedupe_key)
            restaurants.append(restaurant)
            added_this_page += 1

        if len(restaurants) == previous_total:
            stable_rounds += 1
        else:
            stable_rounds = 0
        previous_total = len(restaurants)

        links = data.get('links', {}) if isinstance(data, dict) else {}
        pagination = data.get('pagination', {}) if isinstance(data, dict) else {}
        has_next = bool(links.get('next'))
        total_pages = pagination.get('totalPages') or pagination.get('pageCount')
        if total_pages and current_page >= total_pages:
            break
        if not has_next and added_this_page < current_page_size:
            break
        if stable_rounds >= 2:
            break
        if deadline is not None and time.monotonic() >= deadline:
            break

        next_href = links.get('next', {}).get('href') if isinstance(links.get('next'), dict) else None
        if not next_href:
            break
        next_params = {
            'latitude': lat,
            'longitude': lng,
            **dict(parse_qsl(next_href)),
        }

    return restaurants


def _extract_product_prices(product):
    price_info = product.get('price', {})

    if isinstance(price_info, dict):
        sale_raw = price_info.get('salePrice') or price_info.get('discountedPrice') or 0
        original_raw = price_info.get('originalPrice') or price_info.get('price') or sale_raw
        currency = price_info.get('currency') or price_info.get('currencyCode') or 'TRY'
    else:
        sale_raw = price_info or 0
        original_raw = sale_raw
        currency = 'TRY'

    sale = _normalize_price_major(sale_raw)
    original = _normalize_price_major(original_raw)
    if original <= 0:
        original = sale

    discounted = sale if sale > 0 and sale < original else None
    return original, discounted, currency


def _dedupe_results(items):
    seen = set()
    deduped = []
    for item in items:
        key = (
            item.get('source_type'),
            item.get('store_id'),
            item.get('product_id') or item.get('product_name'),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _restaurant_to_fallback_result(restaurant, query, source_type='restaurant_fallback'):
    restaurant_id = restaurant.get('id')
    restaurant_name = restaurant.get('name')
    if not restaurant_id or not restaurant_name:
        return None

    kitchen = restaurant.get('kitchen', '')
    min_order = _normalize_price_major(restaurant.get('minBasketPrice', 0))
    store_url = _extract_store_url(restaurant)
    return {
        'site': 'Trendyol Go',
        'store_title': restaurant_name,
        'store_id': restaurant_id,
        'product_name': f'{query} - {restaurant_name} ({kitchen})',
        'product_id': None,
        'category': kitchen,
        'price': min_order,
        'discounted': None,
        'currency': 'TRY',
        'price_unit': 'major',
        'in_stock': not (restaurant.get('isClosed', False) or restaurant.get('closed', False)),
        'source_type': source_type,
        'image_url': _extract_restaurant_image_url(restaurant),
        'store_url': store_url,
        'result_url': store_url,
        'distance_km': restaurant.get('location', {}).get('distance'),
    }


def search_trendyol_by_coords(lat, lng, query, max_stores=300, deadline=None):
    results = []
    page = 1

    while len(results) < max_stores:
        data = get_trendyol_restaurants(lat, lng, query=query, page=page)
        restaurants = data.get('restaurants', []) if isinstance(data, dict) else []
        if not restaurants:
            break

        for restaurant in restaurants:
            restaurant_id = restaurant.get('id')
            restaurant_name = restaurant.get('name')
            if not restaurant_id or not restaurant_name:
                continue

            products = restaurant.get('products', []) or []
            matched_in_restaurant = 0
            for product in products:
                product_name = product.get('name', '')
                if not _matches_query(query, product_name):
                    continue

                price, discounted, currency = _extract_product_prices(product)
                results.append({
                    'site': 'Trendyol Go',
                    'store_title': restaurant_name,
                    'store_id': restaurant_id,
                    'product_name': product_name,
                    'product_id': product.get('id') or product.get('productId'),
                    'category': product.get('categoryName') or product.get('category') or restaurant.get('kitchen', ''),
                    'price': price,
                    'discounted': discounted,
                    'currency': currency,
                    'price_unit': 'major',
                    'in_stock': bool(product.get('isAvailable', True)),
                    'source_type': 'menu_item',
                    'image_url': _extract_product_image_url(product, restaurant),
                    'store_url': _extract_store_url(restaurant),
                    'result_url': _extract_result_url(product, restaurant),
                    'distance_km': restaurant.get('location', {}).get('distance'),
                })
                matched_in_restaurant += 1
                if len(results) >= max_stores:
                    break

            if len(results) >= max_stores:
                break

            if matched_in_restaurant == 0 and not products:
                fallback = _restaurant_to_fallback_result(restaurant, query)
                if fallback:
                    results.append(fallback)
                    if len(results) >= max_stores:
                        break

        if len(results) >= max_stores:
            break

        links = data.get('links', {}) if isinstance(data, dict) else {}
        if not links.get('next'):
            break
        page += 1

    results = _dedupe_results(results)
    menu_results = [item for item in results if item.get('source_type') == 'menu_item']
    if menu_results:
        return menu_results[:max_stores]

    fallback_results = []
    restaurants = collect_all_trendyol_restaurants_by_coords(lat, lng, deadline=deadline)
    print(f'    [INFO] Trendyol Go: {len(restaurants)} restoran tarandi')
    query_norm = _normalize_text(query)
    for restaurant in restaurants:
        restaurant_name = restaurant.get('name', '')
        kitchen = _normalize_text(restaurant.get('kitchen', ''))
        source_type = None
        if query_norm and query_norm in _normalize_text(restaurant_name):
            source_type = 'restaurant_match'
        elif query_norm and query_norm in kitchen:
            source_type = 'restaurant_kitchen_match'
        if not source_type:
            continue
        fallback = _restaurant_to_fallback_result(restaurant, query, source_type=source_type)
        if fallback:
            fallback_results.append(fallback)
        if len(fallback_results) >= max_stores:
            break

    if fallback_results:
        return _dedupe_results(fallback_results)[:max_stores]

    return results[:max_stores]


def _candidate_coords_for_city(city_id):
    slug = CITY_SLUG_BY_ID.get(city_id)
    if slug and slug in CITY_SEARCH_POINTS:
        return CITY_SEARCH_POINTS[slug]
    coords = CITY_COORDS.get(city_id)
    return [coords] if coords else []


def search_dish_in_city_trendyol(supplier_id, city_id, query, max_stores=300, user_lat=None, user_lon=None):
    _reset_trendyol_status()
    _ = supplier_id
    all_results = []
    deadline = time.monotonic() + SEARCH_BUDGET_SECONDS
    candidates = (
        [{'lat': user_lat, 'lng': user_lon}]
        if user_lat is not None and user_lon is not None
        else _candidate_coords_for_city(city_id)
    )
    for i, coords in enumerate(candidates):
        if i and time.monotonic() >= deadline:
            print('    [INFO] Trendyol Go: arama butcesi doldu, kalan noktalar atlandi')
            break
        rows = search_trendyol_by_coords(
            coords['lat'], coords['lng'], query, max_stores=max_stores, deadline=deadline
        )
        all_results.extend(rows)
        all_results = _dedupe_results(all_results)
        menu_count = sum(1 for item in all_results if item.get('source_type') == 'menu_item')
        if menu_count >= max_stores:
            break

    menu_results = [item for item in all_results if item.get('source_type') == 'menu_item']
    if menu_results:
        return menu_results[:max_stores]
    return all_results[:max_stores]
