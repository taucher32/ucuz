"""Migros magaza basligindaki mahalleden yaklasik koordinat.

Migros API'si magaza koordinati vermiyor; basliktaki "Ilce (Mahalle Mah.)"
kismi OpenStreetMap Nominatim ile mahalle merkezine cevrilir. Mesafe
mahalle merkezine gore oldugu icin yaklasiktir (distance_approx=True).

Nominatim kullanim kurali: en fazla 1 istek/sn ve sonuclari onbellege alma.
Arama istegi beklemesin diye eksik mahalleler arka plan is parcaciginda
sirayla cozulur; o aramada mesafesiz kalir, sonraki aramalarda gelir.
"""

import json
import queue
import re
import threading
import time

from config import CACHE_DIR
from utils import request_json

NOMINATIM_URL = 'https://nominatim.openstreetmap.org/search'
NOMINATIM_HEADERS = {'User-Agent': 'ucuz-api/1.0'}
NOMINATIM_MIN_INTERVAL = 1.1

# "Sandvic Kulubu, Buyukcekmece (Guzelce Mah.)" -> ("Buyukcekmece", "Guzelce")
_TITLE_RE = re.compile(r',\s*([^,()]+?)\s*\(([^()]+?)\s+Mah\.?\)\s*$')

_CACHE_FILE = CACHE_DIR / 'mahalle_koordinat.json'
_lock = threading.Lock()
_cache = None  # {"ilce|mahalle|sehir": [lat, lon] | None}
_pending = set()
_queue = queue.Queue()
_worker = None


def parse_migros_location(store_title):
    m = _TITLE_RE.search(store_title or '')
    return (m.group(1), m.group(2)) if m else None


def _key(district, neighborhood, city):
    return f'{district}|{neighborhood}|{city}'.lower()


def _load_cache():
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(_CACHE_FILE.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _cache = {}
    return _cache


def _save_cache():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _CACHE_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(_cache, ensure_ascii=False), encoding='utf-8')
    tmp.replace(_CACHE_FILE)


def _nominatim(district, neighborhood, city):
    rows = request_json(
        'GET',
        NOMINATIM_URL,
        params={
            'format': 'json',
            'limit': 1,
            'countrycodes': 'tr',
            'q': f'{neighborhood} Mahallesi, {district}, {city}',
        },
        headers=NOMINATIM_HEADERS,
        timeout=10,
    )
    if not rows:
        return None
    return [round(float(rows[0]['lat']), 5), round(float(rows[0]['lon']), 5)]


def _work():
    while True:
        key, args = _queue.get()
        try:
            coords = _nominatim(*args)
        except Exception as e:
            # Gecici hata: onbellege yazma, sonraki aramada tekrar denenir.
            print(f'    [WARN] Mahalle koordinati alinamadi ({args}): {e}')
            with _lock:
                _pending.discard(key)
        else:
            with _lock:
                _cache[key] = coords
                _pending.discard(key)
                _save_cache()
        time.sleep(NOMINATIM_MIN_INTERVAL)


def _enqueue(key, args):
    global _worker
    if key in _pending:
        return
    _pending.add(key)
    _queue.put((key, args))
    if _worker is None:
        _worker = threading.Thread(target=_work, daemon=True)
        _worker.start()


def has_pending():
    """Kuyrukta cozulmeyi bekleyen mahalle var mi."""
    with _lock:
        return bool(_pending)


def attach_migros_coords(results, city):
    """Bilinen mahalle koordinatlarini sonuclara ekler, eksikleri kuyruga atar."""
    if not city:
        return results
    with _lock:
        cache = _load_cache()
        for r in results:
            loc = parse_migros_location(r.get('store_title'))
            if not loc:
                continue
            key = _key(*loc, city)
            if key not in cache:
                _enqueue(key, (*loc, city))
                continue
            coords = cache[key]
            if coords:
                r['store_lat'], r['store_lon'] = coords
                r['distance_approx'] = True
    return results
