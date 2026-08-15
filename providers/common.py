"""Provider'lar arasinda paylasilan yardimcilar.

Buraya yalnizca gercekten ortak olan seyler girer. Platforma ozgu kalmasi
gereken parcalar (ornegin _extract_image_url) kendi provider dosyasinda durur;
her platformun JSON sekli farkli oldugu icin onlar tekrar degil, adaptordur.

Sorgu eslesmesi platformdan platforma degisiyor. Fark uc eksende toplaniyor
ve matches_query() parametreleriyle ifade ediliyor:

    platform      mode   min_token_len   use_synonyms
    migros        or     1               True
    trendyol      and    3               True
    getir         and    3               True
    yemeksepeti   and    2               False
    tiklagelsin   and    3               True

(trendyol satiri 2026-08-16'da 1'den 3'e duzeltildi - trendyol_provider.py
zaten min_token_len=3 kullaniyordu, tablo bayatlamisti.)
"""

import unicodedata

# NFKD sonrasi geriye kalan Turkce harfler. 'i' NFKD ile ayrismaz,
# bu yuzden acik esleme gerekiyor.
_TR_TRANSLATION = str.maketrans({
    'ı': 'i',
    'ş': 's',
    'ğ': 'g',
    'ü': 'u',
    'ö': 'o',
    'ç': 'c',
})


def normalize_text(value):
    """Metni kucuk harfe indir, aksanlari ve Turkce harfleri ASCII'ye cevir."""
    text = str(value or '').strip().lower()
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    return text.translate(_TR_TRANSLATION)


def to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def to_float_tr(value, default=0.0):
    """Virgullu ondalik ayraci da kabul eder: '12,50' -> 12.5

    Ayri tutuluyor cunku binlik ayraci iceren metinlerde ('1,234') yanlis
    sonuc uretir. Yalnizca HTML'den metin fiyat okuyan Yemeksepeti kullanir.
    """
    try:
        return float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        return default


def looks_like_integer(num):
    return abs(num - round(num)) < 1e-6


def normalize_price_major(value):
    """Kurus cinsinden gelmis olabilecek fiyati TL'ye cevirir.

    price_unit bilgisi olmadigi icin tahmine dayanir. Ayni esik
    yemek2._normalize_price_value icinde de var; ikisi birlikte degismelidir.
    """
    number = to_float(value)
    if number <= 0:
        return 0.0

    # Kurus cinsinden degerleri TL'ye cevir (orn: 7599 -> 75.99)
    if looks_like_integer(number) and 3000 <= number <= 200000:
        return number / 100.0

    return number


# Degerler normalize edilmis (ASCII) olmalidir. Turkce yazim eklemek gereksizdir:
# tokenize_query hem sorguyu hem bu degerleri normalize_text'ten geciriyor,
# dolayisiyla 'cigkofte'nin Turkce yazimi ayni anahtara duser ve olu kayit olur.
SYNONYMS = {
    'durum': ['durum', 'durumluk', 'doner', 'wrap'],
    'doner': ['doner', 'durum', 'wrap'],
    'burger': ['burger', 'hamburger'],
    'hamburger': ['hamburger', 'burger'],
    'tavuk': ['tavuk', 'chicken'],
    'patates': ['patates', 'fries'],
    'kofte': ['kofte', 'meatball'],
    'adana': ['adana', 'adana kebap', 'adana kebabi'],
    'kebap': ['kebap', 'kebabi', 'kebab', 'kebapci'],
    'kebabi': ['kebap', 'kebabi', 'kebab', 'kebapci'],
    'cigkofte': ['cigkofte', 'cig kofte', 'cig koefte'],
}


def expand_token(token):
    return SYNONYMS.get(token, [token])


def tokenize_query(value, min_token_len=1, use_synonyms=True):
    """Sorguyu token gruplarina ayirir. Her grup birbirinin alternatifidir."""
    text = normalize_text(value).replace('-', ' ').replace('_', ' ')
    tokens = [t for t in text.split() if t and len(t) >= min_token_len]
    if not use_synonyms:
        return [[t] for t in tokens]
    return [[normalize_text(x) for x in expand_token(t)] for t in tokens]


def matches_query(query, name, mode='and', min_token_len=1, use_synonyms=True):
    """mode='and': her token grubu eslesmeli. mode='or': biri yeterli."""
    groups = tokenize_query(query, min_token_len, use_synonyms)
    if not groups:
        return True
    name_norm = normalize_text(name)

    def group_hits(group):
        return any(token in name_norm for token in group)

    if mode == 'or':
        return any(group_hits(g) for g in groups)
    return all(group_hits(g) for g in groups)
