import asyncio
import sys
from pathlib import Path

# Proje kokunu path'e ekle
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from yemek2 import PLATFORM_TIMEOUT_SECONDS

from .models import SearchRequest, SearchResponse
from .service import DISABLED_PLATFORMS, build_payload, cache_get, cache_put

# 1 paylasimli CPU / 1 GB RAM'de daha fazla paralel tarama backend'i kilitliyor.
MAX_CONCURRENT_SEARCHES = 3
QUEUE_WAIT_SECONDS = 30

_search_slots = asyncio.Semaphore(MAX_CONCURRENT_SEARCHES)

app = FastAPI(title="Yemek API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/options")
def options():
    return {
        "platforms": ["all"] + [p for p in PLATFORM_TIMEOUT_SECONDS if p not in DISABLED_PLATFORMS],
        "sort_by": ["price", "price_desc", "store", "name", "distance"],
    }


@app.post("/search", response_model=SearchResponse)
async def search(req: SearchRequest):
    cached = cache_get(req)
    if cached is not None:
        return cached

    try:
        await asyncio.wait_for(_search_slots.acquire(), timeout=QUEUE_WAIT_SECONDS)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=503, detail="Sunucu yogun, lutfen biraz sonra tekrar deneyin.")

    try:
        # Sirada beklerken ayni arama bitmis olabilir.
        cached = cache_get(req)
        if cached is not None:
            return cached
        payload = await run_in_threadpool(build_payload, req)
        cache_put(req, payload)
        return payload
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {e}")
    finally:
        _search_slots.release()
