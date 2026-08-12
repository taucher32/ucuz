# Yemek Mobil Backend (FastAPI)

Bu klasor, mevcut scraping fonksiyonlarini bozmadan FastAPI ile API saglar.

## Calistirma

1. Ortami hazirla (root requirements'a ekleyin):

```
pip install fastapi uvicorn
```

2. Sunucuyu baslat:

```
uvicorn yemek_mobil.app:app --host 0.0.0.0 --port 8000
```

## Endpointler

- `GET /health`
- `GET /options`
- `POST /search`

### Ornek istek

```
{
  "query": "lahmacun",
  "city": "istanbul",
  "platform": "all",
  "sort_by": "price",
  "max_stores": 500,
  "only_priced": false,
  "migros_parallel": false,
  "log_json": false,
  "include_raw": false
}
```

## Supabase

Ortam degiskenleri:

- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY` (onerilir) veya `SUPABASE_ANON_KEY`

Veritabani semasi: `yemek_mobil/supabase_schema.sql`
