from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    user_id: str | None = None
    request_id: str | None = None
    query: str = Field(..., description="Aranacak yemek adi")
    city: str = Field(..., description="Sehir adi")
    platform: str = Field("all", description="all|migros|trendyol|getir|yemeksepeti|tiklagelsin")
    sort_by: str = Field("price", description="price|price_desc|store|name|distance")
    user_lat: float | None = None
    user_lon: float | None = None
    max_stores: int = Field(500, ge=1, le=2000)
    only_priced: bool = False
    migros_parallel: bool = False
    log_json: bool = False
    include_raw: bool = False


class SearchCounts(BaseModel):
    migros: int
    trendyol: int
    getir: int
    yemeksepeti: int = 0
    tiklagelsin: int = 0
    total: int
    migros_stores: int
    trendyol_stores: int
    getir_stores: int
    yemeksepeti_stores: int = 0
    tiklagelsin_stores: int = 0


class SearchResponse(BaseModel):
    grouped: Dict[str, List[Dict[str, Any]]]
    all: List[Dict[str, Any]]
    counts: SearchCounts
    warn: str = ""
    raw: Optional[Dict[str, Any]] = None
