"""
Yardımcı fonksiyonlar ve loglama modülü
"""
import logging
import time
import os
from functools import wraps
from typing import Callable, Any, Dict, List, Optional
from pathlib import Path

from config import (
    LOG_LEVEL, 
    LOG_FORMAT, 
    LOG_DATE_FORMAT,
    CACHE_DIR,
    CACHE_TTL,
    SEARCH_LOG_DIR,
    SEARCH_LOG_KEEP,
    DEFAULT_HEADERS,
    REQUEST_TIMEOUT,
    REQUEST_RETRIES,
    RETRY_DELAY,
    CITY_COORDS,
    CITY_ALIASES,
)


# ==================== LOGLAMA SİSTEMİ ====================

def setup_logger(name: str, level: Optional[str] = None) -> logging.Logger:
    """
    Logger oluştur
    
    Args:
        name: Logger adı (genellikle __name__)
        level: Log seviyesi (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    
    Returns:
        Yapılandırılmış logger
    """
    logger = logging.getLogger(name)
    
    # Handler zaten varsa ekleme
    if logger.handlers:
        return logger
    
    # Log seviyesini ayarla
    log_level = level or LOG_LEVEL
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    
    # Console handler
    handler = logging.StreamHandler()
    handler.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    
    # Format
    formatter = logging.Formatter(LOG_FORMAT, LOG_DATE_FORMAT)
    handler.setFormatter(formatter)
    
    logger.addHandler(handler)
    return logger


# ==================== ÖNBELLEK SİSTEMİ ====================

def get_cache_path(key: str) -> Path:
    """Önbellek dosyası yolunu döndür"""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    safe_key = key.replace('/', '_').replace(':', '_').replace(' ', '_')
    return CACHE_DIR / f"{safe_key}.json"


def get_cached(key: str, fetch_func: Callable[[], Any], ttl: int = CACHE_TTL) -> Any:
    """
    Önbellekli veri getir
    
    Args:
        key: Önbellek anahtarı
        fetch_func: Veri getirme fonksiyonu
        ttl: Saniye cinsinden yaşam süresi
    
    Returns:
        Önbellekli veya yeni veri
    """
    import json
    
    cache_path = get_cache_path(key)
    
    # Önbellek kontrolü
    if cache_path.exists():
        mtime = cache_path.stat().st_mtime
        if time.time() - mtime < ttl:
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
    
    # Veri getir
    data = fetch_func()
    
    # Önbelleğe kaydet
    if data:
        try:
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except IOError:
            pass
    
    return data


def clear_cache(pattern: str = "*.json") -> int:
    """
    Önbelleği temizle
    
    Args:
        pattern: Silinecek dosya deseni
    
    Returns:
        Silinen dosya sayısı
    """
    import glob
    
    count = 0
    for cache_file in CACHE_DIR.glob(pattern):
        try:
            cache_file.unlink()
            count += 1
        except OSError:
            pass
    
    return count


# ==================== HTTP İSTEK SİSTEMİ ====================

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def env_flag(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}

def create_session(retries: int = REQUEST_RETRIES, backoff_factor: float = RETRY_DELAY) -> requests.Session:
    """
    Otomatik yeniden deneme ile session oluştur
    
    Args:
        retries: Deneme sayısı
        backoff_factor: Gecikme faktörü
    
    Returns:
        Yapılandırılmış requests session
    """
    session = requests.Session()
    
    retry_strategy = Retry(
        total=retries,
        backoff_factor=backoff_factor,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["HEAD", "GET", "OPTIONS", "POST"]
    )
    
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    session.headers.update(DEFAULT_HEADERS)
    
    return session


_SHARED_SESSION: Optional[requests.Session] = None


def get_session() -> requests.Session:
    global _SHARED_SESSION
    if _SHARED_SESSION is None:
        _SHARED_SESSION = create_session()
    return _SHARED_SESSION


def request_json(
    method: str,
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    data_body: Optional[Any] = None,
    json_body: Optional[Any] = None,
    headers: Optional[Dict[str, str]] = None,
    cookies: Optional[Dict[str, str]] = None,
    timeout: int | float = REQUEST_TIMEOUT,
) -> Any:
    session = get_session()
    merged_headers = dict(session.headers)
    if headers:
        merged_headers.update(headers)

    if env_flag("HTTP_DEBUG"):
        print(f"[HTTP] {method.upper()} {url}")
        if params:
            print(f"[HTTP] params={params}")
        if json_body is not None:
            print(f"[HTTP] json={json_body}")
        if data_body is not None:
            print(f"[HTTP] data={data_body}")

    response = session.request(
        method=method.upper(),
        url=url,
        params=params,
        data=data_body,
        json=json_body,
        headers=merged_headers,
        cookies=cookies,
        timeout=timeout,
    )
    response.raise_for_status()

    if env_flag("HTTP_DEBUG"):
        print(f"[HTTP] status={response.status_code} content-type={response.headers.get('content-type', '')}")

    return response.json()


# ==================== DECORATORS ====================

def retry_on_error(max_retries: int = REQUEST_RETRIES, delay: float = RETRY_DELAY):
    """
    Hata durumunda yeniden deneme decorator'ü
    
    Args:
        max_retries: Maksimum deneme sayısı
        delay: Denemeler arası bekleme süresi (saniye)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            logger = setup_logger(func.__module__)
            
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == max_retries:
                        logger.error(f"{func.__name__} başarısız: {e}")
                        raise
                    logger.warning(f"{func.__name__} hatası (deneme {attempt + 1}/{max_retries}): {e}")
                    time.sleep(delay)
            
        return wrapper
    return decorator


def log_execution(logger: Optional[logging.Logger] = None):
    """
    Fonksiyon çalışma süresini logla
    
    Args:
        logger: Logger instance (opsiyonel)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            log = logger or setup_logger(func.__module__)
            
            log.debug(f"{func.__name__} başladı")
            start = time.time()
            
            try:
                result = func(*args, **kwargs)
                elapsed = time.time() - start
                log.debug(f"{func.__name__} tamamlandı ({elapsed:.2f}s)")
                return result
            except Exception as e:
                elapsed = time.time() - start
                log.error(f"{func.__name__} hatası ({elapsed:.2f}s): {e}")
                raise
        
        return wrapper
    return decorator


# ==================== YARDIMCI FONKSİYONLAR ====================

def normalize_text(text: str) -> str:
    """Metni normalize et (Türkçe karakterler için)"""
    import unicodedata
    
    text = str(text or "").strip().lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    # Türkçe karakterler
    replacements = {
        'ı': 'i', 'ş': 's', 'ğ': 'g', 'ü': 'u', 'ö': 'o', 'ç': 'c'
    }
    for turkish, latin in replacements.items():
        text = text.replace(turkish, latin)
    return text


def resolve_city_slug(city: str) -> str:
    """Normalize et ve alias varsa gerçek il slug'ına çevir"""
    slug = normalize_text(city)
    return CITY_ALIASES.get(slug, slug)


def get_city_coords(city: str) -> Optional[Dict[str, float]]:
    """Şehir adından koordinatları al"""
    slug = resolve_city_slug(city)
    return CITY_COORDS.get(slug)


def validate_city(city: str) -> bool:
    """Geçerli bir şehir mi kontrol et"""
    return resolve_city_slug(city) in CITY_COORDS


def get_all_cities() -> List[str]:
    """Tüm desteklenen şehirleri döndür"""
    return list(CITY_COORDS.keys())


# ==================== DEBUG / TEST LOGGING ====================

def _safe_filename(value: str, max_len: int = 60) -> str:
    import re
    if not value:
        return "empty"
    cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "_", value.strip())
    cleaned = cleaned.strip("_")
    return cleaned[:max_len] if cleaned else "empty"


def write_search_log(meta: Dict[str, Any], payload: Dict[str, Any], raw: Optional[Dict[str, Any]] = None) -> str:
    """
    Her aramayi JSON olarak diske yazar (debug/test modu).

    Args:
        meta: Arama metadata (query, city, platform, timestamps vb.)
        payload: Programin normalize edilmis sonucu
        raw: Platformlardan gelen ham API sonuclari (opsiyonel)
    Returns:
        Yazilan dosya yolu (str)
    """
    import json
    from datetime import datetime

    SEARCH_LOG_DIR.mkdir(parents=True, exist_ok=True)

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
    query_part = _safe_filename(str(meta.get("query", "")))
    city_part = _safe_filename(str(meta.get("city", "")))
    platform_part = _safe_filename(str(meta.get("platform", "")))
    filename = f"{ts}_{platform_part}_{city_part}_{query_part}.json"
    path = SEARCH_LOG_DIR / filename

    data = {
        "meta": meta,
        "payload": payload,
        "raw": raw if raw is not None else {},
    }

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    prune_search_logs()
    return str(path)


def prune_search_logs(keep: int = SEARCH_LOG_KEEP) -> int:
    """En yeni `keep` arama kaydini birakip eskileri siler.

    Dosya adlari UTC zaman damgasiyla basladigi icin sozluk sirasi kronolojik
    siraya esittir; ayrica stat() cagirmaya gerek kalmaz.

    keep <= 0 ise budama yapilmaz. Silinen dosya sayisini dondurur.
    """
    if keep <= 0:
        return 0
    if not SEARCH_LOG_DIR.exists():
        return 0

    files = sorted(SEARCH_LOG_DIR.glob("*.json"))
    stale = files[:-keep]
    removed = 0
    for old in stale:
        try:
            old.unlink()
            removed += 1
        except OSError:
            # Baska bir surec okuyor olabilir; bir sonraki yazimda tekrar denenir.
            pass
    return removed
