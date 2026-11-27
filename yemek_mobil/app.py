import sys
from pathlib import Path

# Proje kokunu path'e ekle
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from yemek2 import PLATFORM_TIMEOUT_SECONDS

from .models import SearchRequest, SearchResponse
from .service import build_payload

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
        "platforms": ["all"] + [p for p in PLATFORM_TIMEOUT_SECONDS if p not in ("yemeksepeti", "getir")],
        "sort_by": ["price", "price_desc", "store", "name", "distance"],
    }


@app.post("/search", response_model=SearchResponse)
async def search(req: SearchRequest):
    try:
        payload = await run_in_threadpool(build_payload, req)
        return payload
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal error: {e}")
