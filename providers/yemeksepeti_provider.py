"""
Yemeksepeti provider - uc adimli yaklasim.

Adim 1 (requests):   /city/{sehir} URL'si ile 48 temel restoran al.
Adim 2 (requests):   Sitemap'ten ek restoran kodlari cek (max_extra).
Adim 3 (Playwright): route.fetch() ile tum vendor menu API'lerini tek
                     browser session'indan sorgula. Vendor response'unda
                     city bilgisi var; dogru sehre ait olmayanlar filtrelenir.

Bilincli olarak stealth kullanilmiyor (playwright-stealth kaldirildi,
2026-08-15). Bot tespitinden aktif kacinma yerine: site tespit edip
bloklarsa bu adim bos donen ve loglayan bir uyari verir, program cokmez.
Bkz. README "Bu Proje Ne Yapiyor - ve Sinirlari".

Kurulum: pip install playwright && playwright install chromium
"""

import asyncio
import random
import re as _re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

import requests as _requests

from providers.common import (
    matches_query,
    normalize_text as _normalize_text,
    to_float_tr as _to_float,
)

YS_BASE_URL = 'https://www.yemeksepeti.com'
YS_VENDOR_API = 'https://tr.fd-api.com/api/v5/vendors'

YS_CITY_SLUGS: Dict[str, str] = {
    'istanbul': 'istanbul', 'ankara': 'ankara', 'izmir': 'izmir',
    'bursa': 'bursa', 'antalya': 'antalya', 'adana': 'adana',
    'konya': 'konya', 'gaziantep': 'gaziantep', 'mersin': 'mersin',
    'samsun': 'samsun', 'kayseri': 'kayseri', 'eskisehir': 'eskisehir',
    'diyarbakir': 'diyarbakir', 'sanliurfa': 'sanliurfa', 'malatya': 'malatya',
    'elazig': 'elazig', 'trabzon': 'trabzon', 'denizli': 'denizli',
    'manisa': 'manisa', 'sakarya': 'adapazari', 'balikesir': 'balikesir',
    'tekirdag': 'tekirdag', 'aydin': 'aydin', 'mugla': 'mugla',
    'hatay': 'hatay', 'kocaeli': 'izmit', 'van': 'van',
    'erzurum': 'erzurum', 'kahramanmaras': 'kahramanmaras',
    'batman': 'batman', 'mardin': 'mardin',
}

_VENDOR_PATH_RE = _re.compile(
    r'href=["\'](?:https://www\.yemeksepeti\.com)?/restaurant/([a-z0-9]{4})/([^"\'>\s?#]+)'
)
_SITEMAP_URL_RE = _re.compile(r'/restaurant/([a-z0-9]{4})/([^<"\s]+)')

_UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
)

_HTML_HEADERS = {
    'User-Agent': _UA,
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'tr-TR,tr;q=0.9',
}

_SEED_REST_URLS = [
    'https://www.yemeksepeti.com/restaurant/h811/sarihan-iskembe-h811',
    'https://www.yemeksepeti.com/restaurant/yyvz/black-burger-and-pizza',
]

# /city/istanbul 403 verdiginde kullanilan statik fallback (onceki basarili testlerden)
_ISTANBUL_FALLBACK: List[Tuple[str, str]] = [
    ('h811', 'sarihan-iskembe-h811'),
    ('jb8w', 'has-cig-kofte-dunyasi-jb8w'),
    ('sj3x', 'bulent-borekcilik-sj3x'),
    ('qu9p', 'as-guneydogu-pizza'),
    ('j3um', 'mcdonalds-j3um'),
    ('elye', 'sufleci'),
    ('yyvz', 'black-burger-and-pizza'),
    ('nd22', 'mcdonalds-mdslmt-postakip'),
    ('yz3e', 'yz3e'),
    ('h2m4', 'h2m4'),
    ('p9kk', 'p9kk'),
    ('ko6k', 'ko6k'),
    ('jb1w', 'jb1w'),
    ('vn5y', 'vn5y'),
    ('w8db', 'corba-go-w8db'),
    ('nreq', 'corba-go-nreq'),
    ('ks50', 'corba-go-ks50'),
    ('z5mc', 'arabica-coffee-house-z5mc'),
    ('whwe', 'kentsal-ev-yemekleri-whwe'),
    ('d335', 'my-salatte-d335'),
]

_SITEMAP_URLS = [
    'https://www.yemeksepeti.com/adventure-map/adventure-map-restaurant-0.xml',
    'https://www.yemeksepeti.com/adventure-map/adventure-map-restaurant-1.xml',
    'https://www.yemeksepeti.com/adventure-map/adventure-map-restaurant-2.xml',
]

_VENDOR_PARAMS = (
    '?include=menus&language_id=2&opening_type=delivery&basket_currency=TRY'
)

# Tek batch'te max paralel sorgu sayisi
_BATCH_SIZE = 400

# Sayfanin kendi /api/v5/vendors/ istegini tetiklemesi icin beklenen sure (sn)
_BATCH_WAIT_SECONDS = 60

# Bot dogrulamasi / rate limit. Gorulunce denemeye devam edilmez; asilmaya
# calisilmaz (README: stealth bilincli olarak kullanilmiyor).
_BLOCK_STATUSES = (403, 429)


def _is_blocked_response(response):
    return response is not None and response.status in _BLOCK_STATUSES

# Sitemap'ten kac ek kod eklenir
_DEFAULT_SITEMAP_EXTRA = 48

# Migros/Getir/Trendyol provider'larindaki _LAST_*_STATUS deseninin ayni.
# _fetch_all_vendors_async denenen vendor sayisi > 0 iken hicbir kayit
# donmezse (en olasi neden: site otomatik erisimi blokluyor, bkz.
# README "Bu Proje Ne Yapiyor - ve Sinirlari") burada isaretlenir.
_LAST_YEMEKSEPETI_STATUS = {
    'had_fetch_error': False,
    'blocked_batches': 0,
}


def _reset_yemeksepeti_status():
    _LAST_YEMEKSEPETI_STATUS['had_fetch_error'] = False
    _LAST_YEMEKSEPETI_STATUS['blocked_batches'] = 0


def _mark_possibly_blocked():
    _LAST_YEMEKSEPETI_STATUS['had_fetch_error'] = True
    _LAST_YEMEKSEPETI_STATUS['blocked_batches'] += 1


def get_last_yemeksepeti_status():
    return dict(_LAST_YEMEKSEPETI_STATUS)


def _should_cache_vendor_records(vendor_records):
    """Muhtemelen bloklanmis (0 kayit + had_fetch_error) sonucu cache'lemeyiz.

    Aksi halde bir sonraki cagri cache-hit yoluna girer, _mark_possibly_blocked()
    hic calismaz ve get_last_yemeksepeti_status() 2 saat boyunca "sorun yok" der -
    halbuki veri hala eksik. Canli testte gozlemlendi (2026-08-16)."""
    return bool(vendor_records) or not _LAST_YEMEKSEPETI_STATUS['had_fetch_error']

# Şehirlere ait semt/mahalle/ilçe adları — sitemap slug eşleştirmesi için.
# Vendor API city_filter zaten yanlış şehirleri eliyor, buradaki amaç
# rastgele sitemap seçimi yerine hedef şehre yakın URL havuzu oluşturmak.
_CITY_SEMTS: Dict[str, frozenset] = {
    'istanbul': frozenset({
        'sisli', 'kadikoy', 'besiktas', 'beyoglu', 'sariyer', 'uskudar', 'bakirkoy',
        'fatih', 'atasehir', 'maltepe', 'pendik', 'kartal', 'umraniye', 'bahcelievler',
        'bagcilar', 'esenyurt', 'avcilar', 'eyup', 'kagithane', 'beykoz', 'beylikduzu',
        'kucukcekmece', 'zeytinburnu', 'gungoren', 'esenler', 'arnavutkoy', 'sultangazi',
        'gaziosmanpasa', 'sultanahmet', 'taksim', 'nisantasi', 'levent', 'mecidiyekoy',
        'etiler', 'maslak', 'gayrettepe', 'bomonti', 'fulya', 'zincirlikuyu', 'bostanci',
        'moda', 'bebek', 'ortakoy', 'tesvikiye', 'harbiye', 'bayrampasa', 'caddebostan',
        'eminonu', 'galata', 'karakoy', 'cihangir', 'kasimpasa', 'tarabya',
        'florya', 'yesilkoy', 'yenikapi', 'aksaray', 'goztepe', 'kozyatagi', 'tuzla',
    }),
    'ankara': frozenset({
        'ankara', 'cankaya', 'kecioren', 'mamak', 'etimesgut', 'sincan',
        'yenimahalle', 'altindag', 'pursaklar', 'kizilay', 'tunali',
        'kavaklidere', 'cukurambar', 'cayyolu', 'oran', 'dikmen',
        'demetevler', 'batikent', 'aktepe', 'ostim',
    }),
    'izmir': frozenset({
        'izmir', 'konak', 'bornova', 'buca', 'karsiyaka', 'gaziemir',
        'narlidere', 'guzelbahce', 'cigli', 'bayrakli', 'balcova',
        'karabaglar', 'alsancak', 'mavisehir', 'ucyol', 'kemeralti',
    }),
    'antalya': frozenset({
        'antalya', 'muratpasa', 'kepez', 'konyaalti', 'dosemealti',
        'aksu', 'lara', 'kaleici', 'guzelyali',
    }),
    'bursa': frozenset({
        'bursa', 'osmangazi', 'yildirim', 'nilufer', 'gemlik', 'mudanya',
        'setbasi', 'kestel', 'inegol', 'gursu',
    }),
    'adana': frozenset({
        'adana', 'seyhan', 'yureir', 'cukurova', 'saricam',
    }),
    'konya': frozenset({
        'konya', 'selcuklu', 'meram', 'karatay',
    }),
    'gaziantep': frozenset({
        'gaziantep', 'sahinbey', 'sehitkamil',
    }),
    'mersin': frozenset({
        'mersin', 'yenisehir', 'mezitli', 'toroslar', 'akdeniz',
    }),
    'samsun': frozenset({
        'samsun', 'canik', 'atakum', 'ilkadim', 'tekkekoy',
    }),
    'kayseri': frozenset({
        'kayseri', 'kocasinan', 'melikgazi', 'talas',
    }),
    'eskisehir': frozenset({
        'eskisehir', 'odunpazari', 'tepebasi',
    }),
    'diyarbakir': frozenset({
        'diyarbakir', 'kayapinar', 'baglar',
    }),
    'sanliurfa': frozenset({
        'sanliurfa', 'urfa', 'karakopru', 'haliliye',
    }),
    'malatya': frozenset({
        'malatya', 'battalgazi', 'yesilyurt',
    }),
    'elazig': frozenset({
        'elazig',
    }),
    'trabzon': frozenset({
        'trabzon', 'ortahisar', 'akcaabat',
    }),
    'denizli': frozenset({
        'denizli', 'pamukkale', 'merkezefendi',
    }),
    'izmit': frozenset({
        'kocaeli', 'izmit', 'gebze', 'darica', 'golcuk', 'izmit',
    }),
    'balikesir': frozenset({
        'balikesir', 'karesi', 'altieylul',
    }),
    'manisa': frozenset({
        'manisa', 'sehzadeler', 'yunusemre',
    }),
    'tekirdag': frozenset({
        'tekirdag', 'corlu', 'ergene', 'cerkezkoy',
    }),
    'hatay': frozenset({
        'hatay', 'antakya', 'iskenderun', 'dortyol', 'samandag',
    }),
    'mugla': frozenset({
        'mugla', 'bodrum', 'marmaris', 'fethiye', 'dalaman', 'ortaca',
    }),
    'aydin': frozenset({
        'aydin', 'efeler', 'kusadasi', 'didim', 'nazilli',
    }),
    'van': frozenset({
        'van', 'tusba', 'ipekyolu',
    }),
    'erzurum': frozenset({
        'erzurum', 'yakutiye', 'palandoken',
    }),
    'kahramanmaras': frozenset({
        'kahramanmaras', 'dulkadiroglu', 'elbistan',
    }),
    'batman': frozenset({
        'batman',
    }),
    'mardin': frozenset({
        'mardin', 'artuklu',
    }),
    'adapazari': frozenset({
        'sakarya', 'adapazari', 'serdivan', 'arifiye',
    }),
}

# İlk sitemap çekiminden sonra semt filtreli URL'leri bellekte tut
_semt_pair_cache: Dict[str, List[Tuple[str, str]]] = {}

# Vendor menü verisi — şehir bazında cache (query bağımsız)
_VENDOR_CACHE_TTL = 7200  # 2 saat
_vendor_cache: Dict[str, Tuple[List[Dict], float]] = {}  # city → (records, timestamp)


# ── Metin yardimcilari ─────────────────────────────────────────────────────

def _matches_query(query: str, name: str) -> bool:
    # Yemeksepeti AND mantigi kullanir, 2 harf alt siniri var ve
    # esanlamli genislemesi yapmaz (vendor adlari zaten serbest metin).
    return matches_query(query, name, mode='and', min_token_len=2, use_synonyms=False)


# ── Adim 1: /city/{sehir} ile temel restoran listesi ────────────────────────

def _get_restaurant_list(city_slug: str) -> List[Tuple[str, str]]:
    """/city/{sehir} ile restoran listesi ceker; 403 durumunda statik fallback kullanir."""
    ys_city = YS_CITY_SLUGS.get(_normalize_text(city_slug), city_slug)
    url = f'{YS_BASE_URL}/city/{ys_city}'
    try:
        r = _requests.get(url, headers=_HTML_HEADERS, timeout=20)
        if r.status_code == 200:
            pairs = list(dict.fromkeys(_VENDOR_PATH_RE.findall(r.text)))
            if pairs:
                print(f'  [YemekSepeti] {len(pairs)} restoran (/city URL)')
                return pairs
        print(f'  [YemekSepeti] Sehir sayfasi {r.status_code} - statik fallback kullaniliyor')
    except Exception as e:
        print(f'  [YemekSepeti] Sehir HTML hatasi: {e} - statik fallback')

    # Fallback: sadece istanbul icin bilinen liste
    if ys_city == 'istanbul':
        print(f'  [YemekSepeti] {len(_ISTANBUL_FALLBACK)} restoran (statik fallback)')
        return list(_ISTANBUL_FALLBACK)
    return []


# ── Adim 2: Sitemap'ten ek restoran kodlari ─────────────────────────────────

def _get_sitemap_vendor_pairs(
    max_extra: int,
    existing_codes: set,
    city_slug: str = '',
) -> List[Tuple[str, str]]:
    """Sitemap XML'lerinden restoran (code, slug) ciftleri ceker.
    city_slug icin bilinen semt listesi varsa slug filtresi uygular ve cache'e kaydeder;
    ikinci aramada sitemap yeniden cekip zaman kaybetmez."""
    if max_extra <= 0:
        return []

    semts = _CITY_SEMTS.get(city_slug, frozenset())

    # Cache'den kullan
    if semts and city_slug in _semt_pair_cache:
        pool = [p for p in _semt_pair_cache[city_slug] if p[0] not in existing_codes]
        random.shuffle(pool)
        selected = pool[:max_extra]
        print(f'  [YemekSepeti] Semt cache\'ten {len(selected)} kod secildi ({city_slug})')
        return selected

    all_pairs: List[Tuple[str, str]] = []
    semt_pairs: List[Tuple[str, str]] = []

    try:
        for sitemap_url in _SITEMAP_URLS:
            r = _requests.get(sitemap_url, headers=_HTML_HEADERS, timeout=30)
            if r.status_code != 200:
                continue
            urls = _re.findall(r'<loc>([^<]+)</loc>', r.text)
            for url in urls:
                m = _SITEMAP_URL_RE.search(url)
                if m:
                    code, slug = m.group(1), m.group(2).rstrip('/')
                    pair = (code, slug)
                    if semts:
                        if any(s in slug for s in semts):
                            semt_pairs.append(pair)
                    else:
                        all_pairs.append(pair)
            # Semt filtresi yoksa ilk dosyada yeterli miktar varsa dur
            if not semts and len(all_pairs) >= max_extra * 3:
                break
    except Exception as e:
        print(f'  [YemekSepeti] Sitemap hatasi: {e}')
        return []

    if semts:
        # Cache'e kaydet — sonraki aramalar sitemap çekmeyecek
        _semt_pair_cache[city_slug] = semt_pairs
        print(f'  [YemekSepeti] {len(semt_pairs)} semt URL\'i cache\'lendi ({city_slug})')
        pool = [p for p in semt_pairs if p[0] not in existing_codes]
    else:
        pool = [p for p in all_pairs if p[0] not in existing_codes]

    random.shuffle(pool)
    selected = pool[:max_extra]
    print(f'  [YemekSepeti] Sitemap\'ten {len(selected)} ek restoran kodu alindi')
    return selected


# ── Adim 3: Playwright route.fetch() ile vendor menu API ────────────────────

def _extract_image(logo: Any) -> str:
    if isinstance(logo, str):
        return logo.replace('%s', '200')
    if isinstance(logo, dict):
        for key in ('url', 'image_url', 'imageUrl', 'file_path'):
            val = logo.get(key)
            if isinstance(val, str) and val:
                return val.replace('%s', '200')
    return ''


def _parse_vendor_to_record(
    data: Dict,
    vendor_code: str,
    vendor_slug: str,
    city_filter: str,
) -> Optional[Dict]:
    """Vendor API verisini sorgu-bağımsız bir record'a çevirir.
    city_filter eşleşmezse None döner (cache'e alınmaz)."""
    if city_filter:
        vendor_city = data.get('city', {}).get('url_key', '')
        if vendor_city and vendor_city != city_filter:
            return None

    rest_name = data.get('name', '')
    rest_id = data.get('code') or vendor_code
    logo = _extract_image(data.get('logo', {}))
    store_url = f'{YS_BASE_URL}/restaurant/{vendor_code}/{vendor_slug}'

    products = []
    for menu in data.get('menus', []):
        for category in menu.get('menu_categories', []):
            cat_name = category.get('name', '')
            for product in category.get('products', []):
                prod_name = product.get('name', '')
                if not prod_name:
                    continue
                variations = product.get('product_variations', [])
                price = _to_float(variations[0].get('price', 0)) if variations else 0.0
                image = (product.get('file_path') or '').replace('%s', '200') or logo
                products.append({
                    'prod_name': prod_name,
                    'prod_id': str(product.get('id') or product.get('code') or ''),
                    'category': cat_name,
                    'price': price,
                    'in_stock': not bool(product.get('is_sold_out', False)),
                    'image_url': image,
                })

    return {
        'rest_name': rest_name,
        'rest_id': str(rest_id),
        'store_url': store_url,
        'products': products,
    }


def _apply_query_filter(vendor_records: List[Dict], query: str) -> List[Dict]:
    """Cache'teki vendor record'larına query filtresi uygular."""
    results = []
    for rec in vendor_records:
        store_url = rec['store_url']
        for prod in rec['products']:
            if not _matches_query(query, prod['prod_name']):
                continue
            results.append({
                'site': 'Yemeksepeti',
                'store_title': rec['rest_name'],
                'store_id': rec['rest_id'],
                'product_name': prod['prod_name'],
                'product_id': prod['prod_id'],
                'category': prod['category'],
                'price': prod['price'],
                'discounted': None,
                'currency': 'TRY',
                'price_unit': 'major',
                'in_stock': prod['in_stock'],
                'image_url': prod['image_url'],
                'store_url': store_url,
                'result_url': store_url,
                'source_type': 'menu_item',
            })
    return results


async def _fetch_all_vendors_async(
    vendor_pairs: List[Tuple[str, str]],
    city_filter: str,
) -> List[Dict]:
    """Playwright + route.fetch() ile tum vendor'lari sorgular.
    Query bağımsız: tüm ürünleri record olarak döndürür, cache'lenebilir.
    city_filter ile yanlış şehirdeki restoranlar atılır.

    Bilincli olarak bot-tespit kacinma (stealth) kullanmiyor. Site erisimi
    bloklarsa hicbir vendor donmez; bu durum sessiz kalmaz, asagida
    _warn_if_blocked() ile aciklayici bir uyari basilir."""
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print('  [YemekSepeti] Playwright yok: pip install playwright && playwright install chromium')
        return []

    all_records: List[Dict] = []
    matched_cities: Dict[str, int] = {}
    site_blocked = False

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=['--no-sandbox', '--disable-dev-shm-usage'],
        )
        ctx = await browser.new_context(
            user_agent=_UA,
            locale='tr-TR',
            timezone_id='Europe/Istanbul',
            viewport={'width': 1280, 'height': 800},
            extra_http_headers={'Accept-Language': 'tr-TR,tr;q=0.9'},
        )
        page = await ctx.new_page()

        for batch_start in range(0, len(vendor_pairs), _BATCH_SIZE):
            batch = vendor_pairs[batch_start: batch_start + _BATCH_SIZE]
            state = {'called': False, 'done': asyncio.Event()}

            async def handle_batch(route, request, _batch=batch, _state=state):
                if _state['called']:
                    await route.continue_()
                    return
                _state['called'] = True

                print(
                    f'  [YemekSepeti] Batch {batch_start // _BATCH_SIZE + 1}: '
                    f'{len(_batch)} vendor sorgulanıyor...'
                )

                async def fetch_one(code: str, slug: str) -> Optional[Dict]:
                    try:
                        resp = await route.fetch(
                            url=f'{YS_VENDOR_API}/{code}{_VENDOR_PARAMS}'
                        )
                        if resp.status == 200:
                            body = await resp.json()
                            data = body.get('data', {})
                            vc = data.get('city', {}).get('url_key', '?')
                            matched_cities[vc] = matched_cities.get(vc, 0) + 1
                            return _parse_vendor_to_record(data, code, slug, city_filter)
                        return None
                    except Exception:
                        return None

                gathered = await asyncio.gather(
                    *[fetch_one(c, s) for c, s in _batch]
                )
                for rec in gathered:
                    if rec is not None:
                        all_records.append(rec)

                await route.continue_()
                _state['done'].set()

            await page.route('**/api/v5/vendors/**', handle_batch)

            opened = False
            for attempt in range(3):
                if state['done'].is_set():
                    break
                try:
                    if batch_start == 0 and not opened:
                        for seed_url in _SEED_REST_URLS:
                            if state['done'].is_set():
                                break
                            response = await page.goto(
                                seed_url, wait_until='networkidle', timeout=35000
                            )
                            if _is_blocked_response(response):
                                site_blocked = True
                                break
                            await page.wait_for_timeout(3000)
                        opened = True
                    else:
                        response = await page.reload(wait_until='networkidle', timeout=35000)
                        if _is_blocked_response(response):
                            site_blocked = True
                        else:
                            await page.wait_for_timeout(3000)
                except Exception as e:
                    print(f'  [YemekSepeti] Sayfa hatasi (deneme {attempt + 1}): {e}')
                if site_blocked:
                    break

            if not site_blocked:
                try:
                    await asyncio.wait_for(state['done'].wait(), timeout=_BATCH_WAIT_SECONDS)
                except asyncio.TimeoutError:
                    print(
                        f'  [YemekSepeti] Batch {batch_start // _BATCH_SIZE + 1} timeout'
                    )

            try:
                await page.unroute('**/api/v5/vendors/**', handle_batch)
            except Exception:
                pass

            if site_blocked:
                break

        try:
            await browser.close()
        except Exception:
            pass

    if site_blocked:
        print(
            '  [YemekSepeti] UYARI: site 403/429 dondurdu (bot dogrulamasi); '
            'denemeye devam edilmedi, stealth kullanilmiyor. '
            'Bkz. README "Bu Proje Ne Yapiyor - ve Sinirlari".'
        )
        _mark_possibly_blocked()
    elif matched_cities:
        top = sorted(matched_cities.items(), key=lambda x: -x[1])[:5]
        print(f'  [YemekSepeti] Sehir dagilimi: {dict(top)}')
    elif vendor_pairs:
        # vendor_pairs doluydu ama tek kayit gelmedi: stealth kaldirildiktan
        # sonra bu, siteinin bot tespiti ile bloklamasinin en olasi isareti.
        # Sessizce bos donmek yerine acikca soyleniyor VE cagirana yansitiliyor
        # (get_last_yemeksepeti_status -> yemek2.py / service.py).
        print(
            '  [YemekSepeti] UYARI: 0 vendor sonuc verdi (denenen: '
            f'{len(vendor_pairs)}). Site otomatik erisimi blokluyor olabilir; '
            'stealth kullanilmiyor. Bkz. README "Bu Proje Ne Yapiyor - ve Sinirlari".'
        )
        _mark_possibly_blocked()

    return all_records


def _dedupe(results: List[Dict]) -> List[Dict]:
    seen = set()
    out = []
    for r in results:
        key = (
            r.get('store_id'),
            r.get('product_id') or r.get('product_name'),
            r.get('price'),
        )
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


# ── Ana fonksiyon ────────────────────────────────────────────────────────────

def search_dish_in_city_yemeksepeti(
    city_slug: str,
    query: str,
    max_stores: int = 300,
    sitemap_extra: int = _DEFAULT_SITEMAP_EXTRA,
) -> List[Dict]:
    """
    Yemeksepeti'nde bir sehirde yemek arar.
    Vendor menü verisi şehir bazında 2 saat cache'lenir — aynı şehirde
    farklı sorgular Playwright çalıştırmaz, rate limit baskısı azalır.
    """
    _reset_yemeksepeti_status()
    ys_city = YS_CITY_SLUGS.get(_normalize_text(city_slug), _normalize_text(city_slug))

    # Cache kontrol
    now = time.time()
    cached = _vendor_cache.get(ys_city)
    if cached and (now - cached[1]) < _VENDOR_CACHE_TTL:
        vendor_records = cached[0]
        remaining = int(_VENDOR_CACHE_TTL - (now - cached[1])) // 60
        print(f'  [YemekSepeti] Cache hit ({ys_city}, {len(vendor_records)} restoran, '
              f'{remaining}dk kaldi)')
    else:
        # Adim 1: temel liste
        base_pairs = _get_restaurant_list(city_slug)
        existing_codes = {code for code, _ in base_pairs}

        # Adim 2: sitemap eki (sehire ozgu semt filtreli)
        extra_pairs = _get_sitemap_vendor_pairs(
            max_extra=min(sitemap_extra, max_stores - len(base_pairs)),
            existing_codes=existing_codes,
            city_slug=ys_city,
        )

        all_pairs = base_pairs + extra_pairs
        to_check = all_pairs[:max_stores]
        print(f'  [YemekSepeti] Toplam {len(to_check)} restoran sorgulanacak '
              f'({len(base_pairs)} temel + {len(extra_pairs)} sitemap eki)')

        # Adim 3: Playwright ile vendor API (query bağımsız)
        def _run():
            return asyncio.run(_fetch_all_vendors_async(to_check, ys_city))

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            with ThreadPoolExecutor(max_workers=1) as pool:
                vendor_records = pool.submit(_run).result(timeout=300)
        else:
            vendor_records = _run()

        if _should_cache_vendor_records(vendor_records):
            _vendor_cache[ys_city] = (vendor_records, now)
            print(f'  [YemekSepeti] {len(vendor_records)} restoran cache\'lendi ({ys_city}, 2 saat)')
        else:
            print(f'  [YemekSepeti] Bloklanmis olabilecek sonuc cache\'lenmedi ({ys_city}), bir sonraki arama yeniden dener')

    # Query filtresi ve dedupe
    results = _apply_query_filter(vendor_records, query)
    results = _dedupe(results)
    print(f'  [YemekSepeti] {len(results)} esleme bulundu')
    return results[:max_stores]
