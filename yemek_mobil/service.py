import threading
import time
from collections import OrderedDict
from typing import Dict, Any, Optional

from yemek2 import (
    _has_visible_price,
    _normalize_result_prices,
    _run_platform_searches,
    find_trendyol_city_id,
    get_city_list,
    get_last_getir_status,
    get_last_migros_status,
    get_last_tiklagelsin_status,
    get_last_trendyol_status,
    get_last_yemeksepeti_status,
    get_trendyol_cities,
    normalize_text,
    sort_results,
)
from providers.geocode import attach_migros_coords, has_pending
from utils import write_search_log
from .supabase_client import get_supabase_client, insert_search_history, upsert_popular_prices
from .models import SearchRequest

CACHE_TTL_SECONDS = 15 * 60

# Mobil API'de kapali platformlar; /options da buradan turetilir.
# - getir: GetirYemek kapandi / Trendyol Go'ya devroldu (getir.com/yemek -> tgoyemek.com), gercek sonuc donmuyor.
# - yemeksepeti: ponytail: gecici devre disi (bot korumasi); geri almak icin listeden cikar.
DISABLED_PLATFORMS = ("getir", "yemeksepeti")
CACHE_MAX_ENTRIES = 256

# ponytail: process-ici bellek; makine durunca/yeniden baslayinca bosalir, coklu makinede paylasilmaz.
_cache: "OrderedDict[tuple, tuple[float, Dict[str, Any]]]" = OrderedDict()
_cache_lock = threading.Lock()


def _cache_key(req: SearchRequest) -> tuple:
    lat = round(req.user_lat, 2) if req.user_lat is not None else None
    lon = round(req.user_lon, 2) if req.user_lon is not None else None
    return (
        normalize_text(req.query), normalize_text(req.city), req.platform, req.sort_by,
        lat, lon, req.max_stores, req.only_priced, req.migros_parallel, req.include_raw,
    )


def cache_get(req: SearchRequest) -> Optional[Dict[str, Any]]:
    key = _cache_key(req)
    with _cache_lock:
        hit = _cache.get(key)
        if hit is None:
            return None
        if time.monotonic() - hit[0] > CACHE_TTL_SECONDS:
            del _cache[key]
            return None
        return hit[1]


def cache_put(req: SearchRequest, payload: Dict[str, Any]) -> None:
    if not payload.get("all"):
        return
    if has_pending():
        # Migros koordinatlari henuz gelmedi; mesafesiz sonucu 15 dk sabitleme.
        return
    key = _cache_key(req)
    with _cache_lock:
        _cache[key] = (time.monotonic(), payload)
        _cache.move_to_end(key)
        while len(_cache) > CACHE_MAX_ENTRIES:
            _cache.popitem(last=False)


def build_payload(req: SearchRequest) -> Dict[str, Any]:
    selected = req.platform
    need_migros = selected in ("all", "migros")
    need_trendyol = selected in ("all", "trendyol")
    need_getir = "getir" not in DISABLED_PLATFORMS and selected in ("all", "getir")
    need_yemeksepeti = "yemeksepeti" not in DISABLED_PLATFORMS and selected in ("all", "yemeksepeti")
    need_tiklagelsin = selected in ("all", "tiklagelsin")
    run_migros = need_migros
    run_trendyol = need_trendyol
    run_getir = need_getir

    migros_city_id = None
    migros_city_name = None
    trendyol_city_id = None

    if need_migros:
        migros_cities = get_city_list()
        if not migros_cities:
            if selected == "all":
                run_migros = False
            else:
                raise RuntimeError("Migros sehir listesi alinamadi.")

        if run_migros:
            if str(req.city).isdigit():
                search_id = int(req.city)
                for c in migros_cities:
                    if c.get("id") == search_id:
                        migros_city_id = c["id"]
                        migros_city_name = c.get("name", "")
                        break
            else:
                search_norm = normalize_text(req.city)
                for c in migros_cities:
                    city_name = c.get("name", "")
                    if search_norm in normalize_text(city_name):
                        migros_city_id = c["id"]
                        migros_city_name = city_name
                        break

            if not migros_city_id:
                if selected == "all":
                    run_migros = False
                else:
                    raise RuntimeError(f"'{req.city}' sehri Migros'ta bulunamadi.")

    if need_trendyol:
        trendyol_cities = get_trendyol_cities()
        if not trendyol_cities:
            if selected == "all":
                run_trendyol = False
            else:
                raise RuntimeError("Trendyol sehir listesi alinamadi.")
        else:
            search_name = migros_city_name if migros_city_name else req.city
            trendyol_city_id = find_trendyol_city_id(trendyol_cities, search_name)
            if not trendyol_city_id:
                if selected == "trendyol":
                    raise RuntimeError(f"'{req.city}' sehri Trendyol'da bulunamadi.")
                if selected == "all":
                    run_trendyol = False

    platform_results = _run_platform_searches(
        query=req.query,
        selected_platform=selected,
        migros_city_id=migros_city_id if run_migros else None,
        trendyol_city_id=trendyol_city_id if run_trendyol else None,
        getir_city=req.city if run_getir else None,
        yemeksepeti_city=req.city if need_yemeksepeti else None,
        tiklagelsin_city=req.city if need_tiklagelsin else None,
        max_stores=req.max_stores,
        use_migros_parallel=req.migros_parallel,
        user_lat=req.user_lat,
        user_lon=req.user_lon,
    )

    grouped = {"migros": [], "trendyol": [], "getir": [], "yemeksepeti": [], "tiklagelsin": []}
    platform_flags = {
        "migros": run_migros,
        "trendyol": run_trendyol,
        "getir": run_getir,
        "yemeksepeti": need_yemeksepeti,
        "tiklagelsin": need_tiklagelsin,
    }
    for key in grouped.keys():
        if not platform_flags.get(key, False):
            continue
        if selected not in ("all", key):
            continue
        rows = _normalize_result_prices(platform_results.get(key, []))
        if key == "migros" and req.user_lat is not None:
            # Migros koordinat vermiyor; mahalle merkezinden yaklasik konum.
            attach_migros_coords(rows, migros_city_name)
        if req.only_priced:
            rows = [x for x in rows if _has_visible_price(x)]
        grouped[key] = sort_results(rows, req.sort_by, req.user_lat, req.user_lon)

    all_rows = grouped["migros"] + grouped["trendyol"] + grouped["getir"] + grouped["yemeksepeti"] + grouped["tiklagelsin"]
    all_rows = sort_results(all_rows, req.sort_by, req.user_lat, req.user_lon)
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

    migros_status = get_last_migros_status() if run_migros else {}
    getir_status = get_last_getir_status() if run_getir else {}
    trendyol_status = get_last_trendyol_status() if run_trendyol else {}
    yemeksepeti_status = get_last_yemeksepeti_status() if need_yemeksepeti else {}
    tiklagelsin_status = get_last_tiklagelsin_status() if need_tiklagelsin else {}
    warns = []
    if selected == "all":
        if not run_migros:
            warns.append("Migros atlanıyor")
        if not run_trendyol:
            warns.append("Trendyol atlanıyor")
    if migros_status.get("had_fetch_error"):
        warns.append("Migros tarafında eksik veri olabilir")
    if getir_status.get("had_fetch_error"):
        warns.append("Getir tarafında eksik veri olabilir")
    if trendyol_status.get("had_fetch_error"):
        warns.append("Trendyol tarafında eksik veri olabilir")
    if yemeksepeti_status.get("had_fetch_error"):
        warns.append("Yemeksepeti tarafında eksik veri olabilir (site erişimi bloklamış olabilir)")
    if tiklagelsin_status.get("had_fetch_error"):
        warns.append("Tıkla Gelsin tarafında eksik veri olabilir")

    payload = {
        "grouped": grouped,
        "all": all_rows,
        "counts": counts,
        "warn": " | ".join(warns),
        "raw": platform_results if req.include_raw else None,
    }

    if req.log_json:
        meta = {
            "source": "api",
            "query": req.query,
            "city": req.city,
            "platform": req.platform,
            "sort_by": req.sort_by,
            "max_stores": req.max_stores,
            "only_priced": req.only_priced,
            "migros_parallel": req.migros_parallel,
            "started_at": time.time(),
        }
        write_search_log(meta, payload, platform_results)

    client = get_supabase_client()
    if client:
        try:
            history_row = {
                "user_id": req.user_id,
                "request_id": req.request_id,
                "query": req.query,
                "city": req.city,
                "platform": req.platform,
                "sort_by": req.sort_by,
                "max_stores": req.max_stores,
                "only_priced": req.only_priced,
                "migros_parallel": req.migros_parallel,
                "total_results": counts["total"],
                "counts": counts,
                "warn": payload["warn"],
            }
            insert_search_history(client, history_row)

            from datetime import datetime
            now_iso = datetime.utcnow().isoformat()
            rows = []
            for r in all_rows:
                product_name = r.get("product_name") or ""
                if not product_name:
                    continue
                store_id = r.get("store_id")
                store_title = r.get("store_title") or ""
                store_key = str(store_id) if store_id else store_title
                if not store_key:
                    continue
                rows.append({
                    "platform": r.get("site") or req.platform,
                    "city": req.city,
                    "product_name": product_name,
                    "store_key": store_key,
                    "store_id": str(store_id) if store_id is not None else None,
                    "store_title": store_title,
                    "last_price": r.get("price"),
                    "last_discounted": r.get("discounted"),
                    "last_seen": now_iso,
                    "updated_at": now_iso,
                    "in_stock": bool(r.get("in_stock", True)),
                    "category": r.get("category"),
                    "image_url": r.get("image_url"),
                })
            upsert_popular_prices(client, rows)
        except Exception as e:
            print(f"[WARN] Supabase write failed: {e}")

    return payload
