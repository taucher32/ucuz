# -*- coding: utf-8 -*-
"""
Yemek Arama Programi - Migros Yemek + Trendyol Go + Getir
Tum platformlarda yemek arama ve fiyat karsilastirma
Moduler versiyon
"""

import argparse
import time
import unicodedata
from math import radians, sin, cos, asin, sqrt
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeoutError

from providers.migros_provider import (
    get_city_list,
    get_last_migros_status,
    search_dish_in_city_migros,
    search_dish_in_city_migros_parallel,
)
from providers.trendyol_provider import (
    get_last_trendyol_status,
    get_trendyol_cities,
    search_dish_in_city_trendyol,
)
from providers.getir_provider import (
    get_last_getir_status,
    search_dish_in_city_getir,
)
from providers.yemeksepeti_provider import (
    get_last_yemeksepeti_status,
    search_dish_in_city_yemeksepeti,
)
from providers.tiklagelsin_provider import (
    get_last_tiklagelsin_status,
    search_dish_in_city_tiklagelsin,
)
from config import CACHE_TTL
from utils import get_cached as shared_get_cached, clear_cache as shared_clear_cache, resolve_city_slug, write_search_log, setup_logger

logger = setup_logger(__name__)


def get_cached(key, fetch_func, ttl=CACHE_TTL):
    return shared_get_cached(key, fetch_func, ttl=ttl)


def clear_cache():
    removed_count = shared_clear_cache()
    print(f'[OK] Önbellek temizlendi ({removed_count} dosya).')


def normalize_text(value):
    if value is None:
        return ''
    text = str(value).strip().lower()
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return text.replace('ı', 'i')


def find_trendyol_city_id(trendyol_cities, city_input):
    if not trendyol_cities:
        return None

    tgl_list = trendyol_cities if isinstance(trendyol_cities, list) else trendyol_cities.get('data', [])
    if not tgl_list:
        return None

    text_input = str(resolve_city_slug(city_input) or '').strip()
    if text_input.isdigit():
        search_id = int(text_input)
        for c in tgl_list:
            city_id = c.get('id', c.get('cityId'))
            if city_id == search_id:
                return city_id

    search_norm = normalize_text(text_input)
    for c in tgl_list:
        city_name = c.get('name', c.get('cityName', ''))
        city_name_norm = normalize_text(city_name)
        if search_norm and (search_norm in city_name_norm or city_name_norm in search_norm):
            return c.get('id', c.get('cityId'))

    return None


def _search_trendyol_suppliers(trendyol_city_id, query, max_stores, user_lat=None, user_lon=None):
    return search_dish_in_city_trendyol(
        1, trendyol_city_id, query, max_stores=max_stores, user_lat=user_lat, user_lon=user_lon
    )


def _search_getir(city, query, max_stores):
    return search_dish_in_city_getir(city, query, max_stores=max_stores)


def _search_yemeksepeti(city, query, max_stores):
    return search_dish_in_city_yemeksepeti(city, query, max_stores=max_stores)


def _search_tiklagelsin(city, query, max_stores, user_lat=None, user_lon=None):
    return search_dish_in_city_tiklagelsin(
        city, query, max_stores=max_stores, user_lat=user_lat, user_lon=user_lon
    )


PLATFORM_TIMEOUT_SECONDS = {
    'migros': 140,
    'trendyol': 55,
    'getir': 70,
    'yemeksepeti': 150,
    # Magaza basina ~0.6s (detail+catalog), 8 paralel; Getir ile Yemeksepeti
    # arasi. Bkz. arastirma_tiklagelsin.md §7.2.
    'tiklagelsin': 90,
}
PLATFORM_RETRY_COUNT = 1

# Trendyol ve Tiklagelsin konuma gore en yakindan tarar, bu yuzden az magaza
# yetiyor; Migros'ta siralama anlamsiz oldugundan oradaki max_stores'a dokunulmuyor.
_NEARBY_PLATFORM_MAX_STORES = 80
# Migros'ta konum bazli siralama yok (API magaza listesinde koordinat vermiyor,
# Istanbul gibi sehirlerde ~10.000 magaza/334 sayfa oldugundan hepsini listeleyip
# ilceye gore filtrelemek de pahali); hiz/kapsam dengesi icin sabit bir tavan.
_MIGROS_MAX_STORES = 180


def _run_job_with_timeout_retry(name, job_func, timeout_seconds, retries):
    last_error = None
    for attempt in range(retries + 1):
        runner = ThreadPoolExecutor(max_workers=1)
        future = runner.submit(job_func)
        try:
            return future.result(timeout=timeout_seconds)
        except FuturesTimeoutError as e:
            last_error = e
            print(f"    [WARN] {name} deneme {attempt + 1}/{retries + 1} timeout ({timeout_seconds}s)")
        except Exception as e:
            last_error = e
            print(f"    [WARN] {name} deneme {attempt + 1}/{retries + 1} hatasi: {e}")
        finally:
            runner.shutdown(wait=False, cancel_futures=True)
        if attempt < retries:
            time.sleep(0.4)

    if last_error:
        raise last_error
    raise RuntimeError(f"{name} aramasi basarisiz")


def _run_platform_searches(
    query,
    selected_platform,
    migros_city_id=None,
    trendyol_city_id=None,
    getir_city=None,
    yemeksepeti_city=None,
    tiklagelsin_city=None,
    max_stores=500,
    use_migros_parallel=False,
    user_lat=None,
    user_lon=None,
):
    jobs = []
    if selected_platform in ('all', 'migros') and migros_city_id:
        migros_max_stores = min(max_stores, _MIGROS_MAX_STORES)
        use_parallel_for_migros = use_migros_parallel or selected_platform == 'all'
        if use_parallel_for_migros:
            jobs.append(('migros', lambda: search_dish_in_city_migros_parallel(migros_city_id, query, max_stores=migros_max_stores)))
        else:
            jobs.append(('migros', lambda: search_dish_in_city_migros(migros_city_id, query, max_stores=migros_max_stores)))
    if selected_platform in ('all', 'trendyol') and trendyol_city_id:
        trendyol_max_stores = min(max_stores, _NEARBY_PLATFORM_MAX_STORES)
        jobs.append(('trendyol', lambda: _search_trendyol_suppliers(trendyol_city_id, query, trendyol_max_stores, user_lat, user_lon)))
    if selected_platform in ('all', 'getir') and getir_city:
        jobs.append(('getir', lambda: _search_getir(getir_city, query, max_stores)))
    if selected_platform in ('all', 'yemeksepeti') and yemeksepeti_city:
        _ys_city = yemeksepeti_city
        jobs.append(('yemeksepeti', lambda: _search_yemeksepeti(_ys_city, query, max_stores)))
    if selected_platform in ('all', 'tiklagelsin') and tiklagelsin_city:
        _tg_city = tiklagelsin_city
        tiklagelsin_max_stores = min(max_stores, _NEARBY_PLATFORM_MAX_STORES)
        jobs.append(('tiklagelsin', lambda: _search_tiklagelsin(_tg_city, query, tiklagelsin_max_stores, user_lat, user_lon)))
    results = {'migros': [], 'trendyol': [], 'getir': [], 'yemeksepeti': [], 'tiklagelsin': [], 'errors': {}}
    if not jobs:
        return results

    with ThreadPoolExecutor(max_workers=len(jobs)) as executor:
        if selected_platform == 'all':
            future_to_name = {
                executor.submit(_run_job_with_timeout_retry, name, fn, PLATFORM_TIMEOUT_SECONDS.get(name, 60), PLATFORM_RETRY_COUNT): name
                for name, fn in jobs
            }
        else:
            future_to_name = {executor.submit(fn): name for name, fn in jobs}

        for future in as_completed(future_to_name):
            name = future_to_name[future]
            try:
                results[name] = future.result()
            except Exception as e:
                results['errors'][name] = str(e)
                print(f"    [FAIL] {name} arama hatasi: {e}")

    return results


def _to_float_price(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _looks_like_integer(num):
    return abs(num - round(num)) < 1e-6


_PRICE_UNIT_WARNED = set()


def _warn_missing_price_unit(site, value, guessed):
    """price_unit set etmeyen provider'i site basina bir kez bildir."""
    key = str(site or 'bilinmeyen')
    if key in _PRICE_UNIT_WARNED:
        return
    _PRICE_UNIT_WARNED.add(key)
    logger.warning(
        "price_unit eksik (site=%s). Fiyat tahmin ediliyor: %s -> %s. "
        "Provider sonucuna 'price_unit': 'major' veya 'minor' ekleyin.",
        key, value, guessed,
    )


def _normalize_price_value(value, unit=None, site=None):
    price = _to_float_price(value)
    if price <= 0:
        return 0.0

    if unit == 'minor':
        return price / 100.0
    if unit == 'major':
        return price

    # Backward-compatible fallback for providers that do not set unit.
    # Sessizce 100'e bolmek yanlis fiyati "en ucuz" gosterebilir; bu yuzden uyar.
    if _looks_like_integer(price) and 3000 <= price <= 200000:
        guessed = price / 100.0
        _warn_missing_price_unit(site, price, guessed)
        return guessed
    _warn_missing_price_unit(site, price, price)
    return price


def _normalize_result_prices(results):
    normalized = []
    for r in results:
        item = dict(r)
        unit = item.get('price_unit')
        site = item.get('site')
        price = _normalize_price_value(item.get('price', 0), unit=unit, site=site)
        discounted = _normalize_price_value(item.get('discounted', 0), unit=unit, site=site)
        if discounted <= 0 or (price > 0 and discounted >= price):
            discounted = 0.0
        item['price'] = price
        item['discounted'] = discounted
        item['price_unit'] = 'major'
        normalized.append(item)
    return normalized


def _get_effective_price(result):
    unit = result.get('price_unit')
    site = result.get('site')
    discounted = _normalize_price_value(result.get('discounted', 0), unit=unit, site=site)
    if discounted > 0:
        return discounted
    return _normalize_price_value(result.get('price', 0), unit=unit, site=site)


def _has_visible_price(result):
    return _get_effective_price(result) > 0


def _format_price(value):
    price = _to_float_price(value)
    if price <= 0:
        return 'N/A'
    return f"{price:.1f}"


def _unique_store_count(items):
    seen = set()
    for r in items:
        store_id = r.get('store_id') or r.get('store_title')
        if store_id:
            seen.add(store_id)
    return len(seen)


def _haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = radians(lat1), radians(lat2)
    dphi = radians(lat2 - lat1)
    dlmb = radians(lon2 - lon1)
    a = sin(dphi / 2) ** 2 + cos(p1) * cos(p2) * sin(dlmb / 2) ** 2
    return 2 * r * asin(sqrt(a))


def sort_results(results, sort_by='price', user_lat=None, user_lon=None):
    def get_price(r):
        return _get_effective_price(r)

    if sort_by == 'price':
        return sorted(results, key=lambda r: (get_price(r) <= 0, get_price(r)))
    if sort_by == 'price_desc':
        return sorted(results, key=lambda r: (get_price(r) > 0, get_price(r)), reverse=True)
    if sort_by == 'store':
        return sorted(results, key=lambda r: r.get('store_title', ''))
    if sort_by == 'name':
        return sorted(results, key=lambda r: r.get('product_name', ''))
    if sort_by == 'distance' and user_lat is not None and user_lon is not None:
        def get_distance(r):
            if r.get('distance_km') is not None:
                return r['distance_km']
            lat, lon = r.get('store_lat'), r.get('store_lon')
            if lat is None or lon is None:
                return None
            dist = round(_haversine_km(user_lat, user_lon, lat, lon), 2)
            r['distance_km'] = dist
            return dist
        return sorted(results, key=lambda r: (get_distance(r) is None, get_distance(r) or 0))
    return results


def search_with_args(args):
    selected = args.platform
    need_migros = selected in ('all', 'migros')
    need_trendyol = selected in ('all', 'trendyol')
    need_getir = selected in ('all', 'getir')
    run_migros = need_migros
    run_trendyol = need_trendyol
    run_getir = need_getir

    migros_cities = None
    trendyol_cities = None

    if need_migros:
        migros_cities = get_city_list() if args.no_cache else get_cached('migros_cities', get_city_list)
        if not migros_cities:
            if selected == 'all':
                print("UYARI: Migros sehir listesi alinamadi, Migros atlanacak.")
                run_migros = False
            else:
                print("HATA: Migros sehir listesi alinamadi.")
                return

    if need_trendyol:
        trendyol_cities = get_trendyol_cities() if args.no_cache else get_cached('trendyol_cities', get_trendyol_cities)
        if not trendyol_cities:
            if selected == 'all':
                print("UYARI: Trendyol sehir listesi alinamadi, Trendyol atlanacak.")
                run_trendyol = False
            else:
                print("HATA: Trendyol sehir listesi alinamadi.")
                return

    migros_city_id = None
    migros_city_name = None
    if run_migros:
        if args.city.isdigit():
            search_id = int(args.city)
            for c in migros_cities:
                if c.get('id') == search_id:
                    migros_city_id = c['id']
                    migros_city_name = c.get('name', '')
                    break
        else:
            search_lower = normalize_text(args.city)
            # exact match first
            for c in migros_cities:
                city_name = c.get('name', '')
                if search_lower == normalize_text(city_name):
                    migros_city_id = c['id']
                    migros_city_name = city_name
                    break
            if not migros_city_id:
                for c in migros_cities:
                    city_name = c.get('name', '')
                    if search_lower in normalize_text(city_name):
                        migros_city_id = c['id']
                        migros_city_name = city_name
                        break

        if not migros_city_id:
            if selected == 'all':
                print(f"UYARI: '{args.city}' sehri Migros'ta bulunamadi, Migros atlanacak.")
                run_migros = False
            else:
                print(f"HATA: '{args.city}' sehri Migros'ta bulunamadi.")
                return

    trendyol_city_id = None
    if run_trendyol:
        search_name = migros_city_name if migros_city_name else args.city
        trendyol_city_id = find_trendyol_city_id(trendyol_cities, search_name)
        if not trendyol_city_id and selected == 'trendyol':
            print(f"HATA: '{args.city}' sehri Trendyol'da bulunamadi.")
            return
        if not trendyol_city_id and selected == 'all':
            print(f"UYARI: '{args.city}' sehri Trendyol'da bulunamadi, Trendyol atlanacak.")
            run_trendyol = False

    print(f"\n[*] '{args.query}' araniyor ({args.city})...\n")
    print('[*] Platformlarda paralel araniyor...')

    need_yemeksepeti = selected in ('all', 'yemeksepeti')
    need_tiklagelsin = selected in ('all', 'tiklagelsin')

    platform_results = _run_platform_searches(
        query=args.query,
        selected_platform=selected,
        migros_city_id=migros_city_id if run_migros else None,
        trendyol_city_id=trendyol_city_id if run_trendyol else None,
        getir_city=args.city if run_getir else None,
        yemeksepeti_city=args.city if need_yemeksepeti else None,
        tiklagelsin_city=args.city if need_tiklagelsin else None,
        max_stores=args.max_stores,
        use_migros_parallel=args.parallel,
    )

    migros_results = platform_results['migros']
    trendyol_results = platform_results['trendyol']
    getir_results = platform_results['getir']
    yemeksepeti_results = platform_results['yemeksepeti']
    tiklagelsin_results = platform_results['tiklagelsin']

    migros_status = get_last_migros_status() if run_migros else {}
    migros_failed = bool(platform_results.get('errors', {}).get('migros'))
    migros_fetch_warning = bool(migros_status.get('had_fetch_error'))

    getir_status = get_last_getir_status() if run_getir else {}
    getir_failed = bool(platform_results.get('errors', {}).get('getir'))
    getir_fetch_warning = bool(getir_status.get('had_fetch_error'))

    trendyol_status = get_last_trendyol_status() if run_trendyol else {}
    trendyol_failed = bool(platform_results.get('errors', {}).get('trendyol'))
    trendyol_fetch_warning = bool(trendyol_status.get('had_fetch_error'))

    yemeksepeti_status = get_last_yemeksepeti_status() if need_yemeksepeti else {}
    yemeksepeti_failed = bool(platform_results.get('errors', {}).get('yemeksepeti'))
    yemeksepeti_fetch_warning = bool(yemeksepeti_status.get('had_fetch_error'))

    tiklagelsin_status = get_last_tiklagelsin_status() if need_tiklagelsin else {}
    tiklagelsin_failed = bool(platform_results.get('errors', {}).get('tiklagelsin'))
    tiklagelsin_fetch_warning = bool(tiklagelsin_status.get('had_fetch_error'))

    if run_migros:
        if len(migros_results) == 0 and (migros_failed or migros_fetch_warning):
            print('    [WARN] Migros aramasi timeout/fetch hatasi nedeniyle eksik olabilir')
        else:
            print(f"    [OK] Migros: {len(migros_results)} sonuc")
    if run_trendyol:
        if len(trendyol_results) == 0 and (trendyol_failed or trendyol_fetch_warning):
            print('    [WARN] Trendyol aramasi timeout/fetch hatasi nedeniyle eksik olabilir')
        else:
            print(f"    [OK] Trendyol: {len(trendyol_results)} sonuc")
    if run_getir:
        if len(getir_results) == 0 and (getir_failed or getir_fetch_warning):
            print('    [WARN] Getir aramasi timeout/fetch hatasi nedeniyle eksik olabilir')
        else:
            print(f"    [OK] Getir: {len(getir_results)} sonuc")
    if need_yemeksepeti:
        if len(yemeksepeti_results) == 0 and (yemeksepeti_failed or yemeksepeti_fetch_warning):
            print('    [WARN] Yemeksepeti aramasi timeout/fetch hatasi nedeniyle eksik olabilir')
        else:
            print(f"    [OK] Yemeksepeti: {len(yemeksepeti_results)} sonuc")
    if need_tiklagelsin:
        if len(tiklagelsin_results) == 0 and (tiklagelsin_failed or tiklagelsin_fetch_warning):
            print('    [WARN] Tikla Gelsin aramasi timeout/fetch hatasi nedeniyle eksik olabilir')
        else:
            print(f"    [OK] Tikla Gelsin: {len(tiklagelsin_results)} sonuc")

    platform_groups = []
    if run_migros:
        platform_groups.append(('Migros Yemek', migros_results))
    if run_trendyol:
        platform_groups.append(('Trendyol Go', trendyol_results))
    if run_getir:
        platform_groups.append(('Getir Yemek', getir_results))
    if need_yemeksepeti:
        platform_groups.append(('Yemeksepeti', yemeksepeti_results))
    if need_tiklagelsin:
        platform_groups.append(('Tikla Gelsin', tiklagelsin_results))

    prepared_groups = []
    total_count = 0

    for platform_name, raw_items in platform_groups:
        items = _normalize_result_prices(raw_items)
        if args.only_priced:
            items = [x for x in items if _has_visible_price(x)]
        items = sort_results(items, args.sort)
        prepared_groups.append((platform_name, items))
        total_count += len(items)

    grouped = {"migros": [], "trendyol": [], "getir": [], "yemeksepeti": [], "tiklagelsin": []}
    prepared_map = {name: items for name, items in prepared_groups}
    if run_migros:
        grouped["migros"] = prepared_map.get('Migros Yemek', [])
    if run_trendyol:
        grouped["trendyol"] = prepared_map.get('Trendyol Go', [])
    if run_getir:
        grouped["getir"] = prepared_map.get('Getir Yemek', [])
    if need_yemeksepeti:
        grouped["yemeksepeti"] = prepared_map.get('Yemeksepeti', [])
    if need_tiklagelsin:
        grouped["tiklagelsin"] = prepared_map.get('Tikla Gelsin', [])

    all_rows = grouped["migros"] + grouped["trendyol"] + grouped["getir"] + grouped["yemeksepeti"] + grouped["tiklagelsin"]
    counts = {
        "migros": len(grouped["migros"]),
        "trendyol": len(grouped["trendyol"]),
        "getir": len(grouped["getir"]),
        "yemeksepeti": len(grouped["yemeksepeti"]),
        "tiklagelsin": len(grouped["tiklagelsin"]),
        "total": len(all_rows),
        "migros_stores": len({r.get('store_id') or r.get('store_title') for r in grouped["migros"] if r.get('store_id') or r.get('store_title')}),
        "trendyol_stores": len({r.get('store_id') or r.get('store_title') for r in grouped["trendyol"] if r.get('store_id') or r.get('store_title')}),
        "getir_stores": len({r.get('store_id') or r.get('store_title') for r in grouped["getir"] if r.get('store_id') or r.get('store_title')}),
        "yemeksepeti_stores": len({r.get('store_id') or r.get('store_title') for r in grouped["yemeksepeti"] if r.get('store_id') or r.get('store_title')}),
        "tiklagelsin_stores": len({r.get('store_id') or r.get('store_title') for r in grouped["tiklagelsin"] if r.get('store_id') or r.get('store_title')}),
    }

    payload = {"grouped": grouped, "all": all_rows, "counts": counts, "warn": ""}
    if args.log_json:
        meta = {
            "source": "cli",
            "query": args.query,
            "city": args.city,
            "platform": selected,
            "sort_by": args.sort,
            "max_stores": args.max_stores,
            "only_priced": args.only_priced,
            "migros_parallel": args.parallel,
            "no_cache": args.no_cache,
        }
        write_search_log(meta, payload, platform_results)

    if total_count == 0:
        print('\nFIYATLI SONUC BULUNAMADI.' if args.only_priced else '\nHIC SONUC BULUNAMADI.')
        return

    print(f"\n{'=' * 80}")
    print(f"TOPLAM {total_count} SONUC (siralama: {args.sort}, platform bazli)")
    print(f"{'=' * 80}\n")

    for platform_name, items in prepared_groups:
        print(f"--- {platform_name} ({len(items)} sonuc, { _unique_store_count(items) } magaza) ---")
        if not items:
            print('Sonuc yok.')
            print()
            continue

        for r in items:
            site = r.get('site', platform_name)
            store = r.get('store_title', '')
            product = r.get('product_name', '')
            price = _normalize_price_value(r.get('price', 0))
            discounted = _normalize_price_value(r.get('discounted', 0))
            price_str = _format_price(price)
            price_label = f"{price_str} TL" if price_str != 'N/A' else 'N/A'

            if discounted > 0 and discounted != price:
                disc_str = _format_price(discounted)
                disc_label = f"{disc_str} TL" if disc_str != 'N/A' else 'N/A'
                print(f"{site:15} | {store:25} | {product:30} | {price_label} -> {disc_label}")
            else:
                print(f"{site:15} | {store:25} | {product:30} | {price_label}")
        print()


def main():
    parser = argparse.ArgumentParser(
        description='Yemek Arama Programi - Migros + Trendyol + Getir (Moduler)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Ornekler:
  python yemek2.py -q lahmacun -c istanbul
  python yemek2.py -q burger -c ankara --sort price
  python yemek2.py -q pizza -c izmir --parallel -m 100
  python yemek2.py -q burger -c istanbul --platform migros
  python yemek2.py -q pizza -c ankara --platform trendyol
  python yemek2.py -q burger -c istanbul --platform getir
  python yemek2.py --clear-cache
  python yemek2.py --help
        '''
    )

    parser.add_argument('-q', '--query', type=str, help='Aranacak yemek adi')
    parser.add_argument('-c', '--city', type=str, help='Sehir adi')
    parser.add_argument('-s', '--sort', type=str, default='price', choices=['price', 'price_desc', 'store', 'name'])
    parser.add_argument('-m', '--max-stores', type=int, default=500, help='Taranacak max magaza sayisi (500 onerilir)')
    parser.add_argument('-p', '--parallel', action='store_true')
    parser.add_argument('--no-cache', action='store_true')
    parser.add_argument('--clear-cache', action='store_true')
    parser.add_argument('--only-priced', action='store_true', help='Sadece fiyati bulunan sonuclari goster')
    parser.add_argument('--log-json', action='store_true', help='Her aramayi JSON olarak kaydet')
    parser.add_argument(
        '--platform',
        type=str,
        default='all',
        choices=['all', 'migros', 'trendyol', 'getir', 'yemeksepeti', 'tiklagelsin'],
        help='Arama yapilacak platform secimi'
    )

    args = parser.parse_args()

    if args.clear_cache:
        clear_cache()
        return

    print('=' * 60)
    print('Yemek Arama - Migros + Trendyol + Getir (Moduler)')
    print('=' * 60)

    if not args.query:
        args.query = input('Aranacak yemek adi: ').strip()
    if not args.city:
        args.city = input('Sehir adi: ').strip()

    if not args.query or not args.city:
        print('HATA: Yemek adi ve sehir adi bos birakilamaz.')
        return

    search_with_args(args)


if __name__ == '__main__':
    main()
