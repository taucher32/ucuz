"""
Proje yapılandırma dosyası
Ortam değişkenleri ve sabitler
"""
import os
from pathlib import Path

# Proje kök dizini
PROJECT_ROOT = Path(__file__).parent

# ==================== GÜVENLİK ====================
# Ortam değişkenlerinden API anahtarlarını al

TRENDYOL_COOKIES = {
    'guest-token': os.environ.get('TRENDYOL_GUEST_TOKEN', ''),
    'tgo-pid': os.environ.get('TRENDYOL_TGO_PID', ''),
    'tgo-sid': os.environ.get('TRENDYOL_TGO_SID', ''),
}

# Getir API
GETIR_API_KEY = os.environ.get('GETIR_API_KEY', '')

# ==================== ŞEHİR KOORDİNATLARI ====================
# Tüm platformlarda ortak şehir koordinatları
# Not: Koordinat bazli API (restaurants/filters) 77 ile destekleniyor

CITY_COORDS = {
    # Buyuk sehirler
    'istanbul': {'lat': 41.0082, 'lng': 28.9784},
    'ankara': {'lat': 39.9334, 'lng': 32.8597},
    'izmir': {'lat': 38.4192, 'lng': 27.1287},
    'bursa': {'lat': 40.1826, 'lng': 29.0665},
    'antalya': {'lat': 36.8969, 'lng': 30.7133},
    'adana': {'lat': 37.0016, 'lng': 35.3213},
    'konya': {'lat': 37.8746, 'lng': 32.4932},
    'gaziantep': {'lat': 37.0662, 'lng': 37.3833},
    'mersin': {'lat': 36.8000, 'lng': 34.6333},
    'samsun': {'lat': 41.2928, 'lng': 36.3313},
    'kayseri': {'lat': 38.7312, 'lng': 35.4787},
    'eskisehir': {'lat': 39.7667, 'lng': 30.5256},
    
    # Diger sehirler
    'diyarbakir': {'lat': 37.9144, 'lng': 40.2306},
    'sanliurfa': {'lat': 37.1591, 'lng': 38.7969},
    'malatya': {'lat': 38.3552, 'lng': 38.3095},
    'elazig': {'lat': 38.6810, 'lng': 39.2264},
    'trabzon': {'lat': 41.0027, 'lng': 39.7168},
    'denizli': {'lat': 37.7765, 'lng': 29.0864},
    'manisa': {'lat': 38.6191, 'lng': 27.4289},
    'sakarya': {'lat': 40.6940, 'lng': 30.4358},
    'balikesir': {'lat': 39.6484, 'lng': 27.8826},
    'tekirdag': {'lat': 40.9836, 'lng': 27.5128},
    'aydin': {'lat': 37.8560, 'lng': 27.8416},
    'igdir': {'lat': 39.9237, 'lng': 44.0450},
    'kocaeli': {'lat': 40.8533, 'lng': 29.8815},
    'siirt': {'lat': 37.9293, 'lng': 41.9413},
    
    # Muğla ilçeleri (merkez çalışmıyor)
    'mugla': {'lat': 37.0343, 'lng': 27.4350},  # Bodrum koordinatları
    
    # Yeni eklenen iller (koordinat bazli API ile)
    'bartin': {'lat': 41.6370, 'lng': 32.3336},
    'zonguldak': {'lat': 41.4567, 'lng': 31.7987},
    'karabuk': {'lat': 41.2061, 'lng': 32.6204},
    'usak': {'lat': 38.6742, 'lng': 29.4058},
    'bilecik': {'lat': 40.1425, 'lng': 29.9793},
    # Hatay ilçeleri
    'hatay': {'lat': 36.3, 'lng': 36.1},
    # Sirnak
    'sirnak': {'lat': 37.5, 'lng': 42.5},
    # Burdur
    'burdur': {'lat': 37.7183, 'lng': 30.2823},
    # Mus
    'mus': {'lat': 38.7345, 'lng': 41.4910},
    
    # Diger 77 il
    'adiyaman': {'lat': 37.7636, 'lng': 38.2773},
    'afyonkarahisar': {'lat': 38.7312, 'lng': 30.5387},
    'agri': {'lat': 39.7191, 'lng': 43.0503},
    'aksaray': {'lat': 38.3687, 'lng': 34.0370},
    'amasya': {'lat': 40.6499, 'lng': 35.8353},
    'ardahan': {'lat': 41.1105, 'lng': 42.7022},
    'artvin': {'lat': 41.1828, 'lng': 41.8183},
    'batman': {'lat': 37.8812, 'lng': 41.1351},
    'bayburt': {'lat': 40.2552, 'lng': 40.2249},
    'bingol': {'lat': 38.8855, 'lng': 40.4966},
    'bitlis': {'lat': 38.4004, 'lng': 42.1095},
    'bolu': {'lat': 40.7355, 'lng': 31.6061},
    'canakkale': {'lat': 40.1553, 'lng': 26.4142},
    'cankiri': {'lat': 40.6013, 'lng': 33.6134},
    'corum': {'lat': 40.5489, 'lng': 34.9533},
    'duzce': {'lat': 40.8438, 'lng': 31.1565},
    'edirne': {'lat': 41.6771, 'lng': 26.5557},
    'erzincan': {'lat': 39.7500, 'lng': 39.5000},
    'erzurum': {'lat': 39.9043, 'lng': 41.2679},
    'giresun': {'lat': 40.9128, 'lng': 38.3895},
    'gumushane': {'lat': 40.4386, 'lng': 39.5086},
    'hakkari': {'lat': 37.5744, 'lng': 43.7408},
    'isparta': {'lat': 37.7648, 'lng': 30.5566},
    'kars': {'lat': 40.6167, 'lng': 43.1000},
    'kastamonu': {'lat': 41.3887, 'lng': 33.7827},
    'kirklareli': {'lat': 41.7333, 'lng': 27.2167},
    'kirsehir': {'lat': 39.1425, 'lng': 34.1709},
    'kilis': {'lat': 36.7184, 'lng': 37.1212},
    'kirikkale': {'lat': 39.8468, 'lng': 33.5153},
    'kutahya': {'lat': 39.4242, 'lng': 29.9833},
    'kahramanmaras': {'lat': 37.5858, 'lng': 36.9371},
    'mardin': {'lat': 37.3212, 'lng': 40.7245},
    'nevsehir': {'lat': 38.6939, 'lng': 34.6857},
    'nigde': {'lat': 37.9667, 'lng': 34.6939},
    'ordu': {'lat': 40.9839, 'lng': 37.8764},
    'osmaniye': {'lat': 37.0742, 'lng': 36.2478},
    'rize': {'lat': 41.0201, 'lng': 40.5234},
    'sinop': {'lat': 42.0231, 'lng': 35.1531},
    'sivas': {'lat': 39.7477, 'lng': 37.0179},
    'tokat': {'lat': 40.3167, 'lng': 36.5500},
    'tunceli': {'lat': 39.1079, 'lng': 39.5401},
    'van': {'lat': 38.4891, 'lng': 43.4089},
    'yozgat': {'lat': 39.8181, 'lng': 34.8147},
    'yalova': {'lat': 40.6500, 'lng': 29.2667},
    'karaman': {'lat': 37.1759, 'lng': 33.2287},
}

# Şehir listesi
CITY_ALIASES = {
    'bodrum': 'mugla',
    'fethiye': 'mugla',
    'marmaris': 'mugla',
    'milas': 'mugla',
    'iskenderun': 'hatay',
    'dortyol': 'hatay',
}

CITIES = list(CITY_COORDS.keys())

# ==================== ÖNBELLEK AYARLARI ====================
CACHE_DIR = PROJECT_ROOT / '.cache'
SEARCH_LOG_DIR = PROJECT_ROOT / 'search_logs'
# log_json=true ile yazilan arama kayitlarindan kac tanesi tutulacak.
# Kayit basina ~240 KB; rotasyon olmadan surekli acik birakilirsa sinirsiz buyur.
# 0 veya negatif deger budamayi kapatir.
SEARCH_LOG_KEEP = 200
CACHE_TTL = 3600  # saniye

# ==================== HTTP AYARLARI ====================
DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'application/json',
    'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7',
}

REQUEST_TIMEOUT = 15
REQUEST_RETRIES = 3
RETRY_DELAY = 2  # saniye

# ==================== LOGLAMA ====================
LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'