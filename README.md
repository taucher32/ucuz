# Ucuz Mobil Surum

Bu klasor, `yemek_programi` icin bagimsiz mobil surum paketidir.

Icerik:

- `yemek_mobil_flutter/`: Flutter mobil uygulama
- `yemek_mobil/`: FastAPI mobil backend
- `providers/`, `yemek2.py`, `config.py`, `utils.py`: backendin kullandigi cekirdek scraping kodlari

Calistirma:

1. Backend bagimliliklarini yukleyin:

```powershell
pip install -r requirements.txt
playwright install chromium   # sadece Yemeksepeti icin
```

2. Backend'i baslatin:

```powershell
uvicorn yemek_mobil.app:app --host 0.0.0.0 --port 8000
```

3. Flutter uygulamasini calistirin:

```powershell
cd yemek_mobil_flutter
flutter pub get
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

Supabase kullanacaksaniz ek olarak `SUPABASE_URL` ve `SUPABASE_ANON_KEY` de verin.

## Testler

Birim testler stdlib `unittest` ile yazildi, ek bagimlilik gerekmez:

```powershell
python -m unittest discover -s tests -t .
```

Ag erisimi gerektirmezler; normalize/fiyat/siralama mantigini ve API
sozlesmesini kontrol ederler.

## Entegrasyon Notlari

- Trendyol icin resmi partner dokumantasyonu vardir. Marketplace entegrasyonunda Basic Auth ve `User-Agent` zorunludur; bu ayarlar satici/partner panelinden alinan bilgilerle kullanilir.
- Getir icin de partner/developer akislari ayri olabilir; tuketici uygulamasinin arka plan istekleri resmi partner entegrasyonu ile ayni kabul edilmemelidir.
- Bu projedeki Trendyol/Getir/Migros provider'lari resmi seller/partner API anahtari kullanmaz. Kamuya acik web/veri akislari ve dayanikli `requests` cagrilari ile calisir.
- Ozel `authorization`, `x-agent`, cihaz imzasi veya benzeri gizli basliklar projede kullanilmaz ve eklenmemelidir.

## HTTP Debug

- Backend HTTP loglarini acmak icin:

```powershell
$env:HTTP_DEBUG='1'
uvicorn yemek_mobil.app:app --host 0.0.0.0 --port 8000
```

- Flutter istemci loglarini acmak icin:

```powershell
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000 --dart-define=LOG_HTTP=true
```

- Her aramayi ham/normalize sonucuyla diske yazmak icin API isteginde `log_json=true` kullanilabilir. Kayitlar `search_logs/` altina yazilir.

Not:

- Diger klasorleri silseniz bile `ucuz` altindaki bu kopya mobil surum icin yeterlidir.
- Bu islem mevcut klasorleri silmez veya degistirmez.
