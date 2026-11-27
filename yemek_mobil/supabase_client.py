import os
from typing import Optional, Dict, Any, List

from supabase import create_client, Client


def get_supabase_client() -> Optional[Client]:
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip() or os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if not url or not key:
        return None
    try:
        return create_client(url, key)
    except Exception as e:
        print(f"[WARN] Supabase client olusturulamadi: {e}")
        return None


def insert_search_history(client: Client, row: Dict[str, Any]) -> None:
    client.table("search_history").insert(row).execute()


def upsert_popular_prices(client: Client, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    client.table("popular_prices").upsert(rows, on_conflict="platform,city,product_name,store_key").execute()
