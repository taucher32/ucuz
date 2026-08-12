# Yemek Mobil Flutter

Minimalist ucuz arayuzu. FastAPI backend ve Supabase ile calisir.

## Calistirma

```
flutter pub get
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000   --dart-define=SUPABASE_URL=YOUR_URL   --dart-define=SUPABASE_ANON_KEY=YOUR_KEY
```

Supabase kullanmayacaksaniz `SUPABASE_URL` ve `SUPABASE_ANON_KEY` vermeyin.

## Debug

Flutter istemcisinin backend isteklerini konsolda gormek icin:

```
flutter run --dart-define=API_BASE_URL=http://127.0.0.1:8000 --dart-define=LOG_HTTP=true
```

Backend tarafinda ham istek/yanit akislarini gormek icin root klasorde:

```
$env:HTTP_DEBUG='1'
uvicorn yemek_mobil.app:app --host 0.0.0.0 --port 8000
```
