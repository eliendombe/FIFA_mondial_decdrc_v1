from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import os
import httpx
import asyncio
import time
from typing import Any, Dict

app = FastAPI(title="WorldCup Proxy API - FastAPI", version="0.1")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

# Configuration via env
WORLD_CUP_BASE_URL = os.getenv(
    "WORLD_CUP_BASE_URL", "https://26worldcup.github.io/api/v1/cup/2026"
)
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "10"))
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "60"))

_client: httpx.AsyncClient | None = None
_cache: Dict[str, Dict[str, Any]] = {}
_cache_lock = asyncio.Lock()


async def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(REQUEST_TIMEOUT, connect=5.0))
    return _client


async def cached_fetch_json(url: str) -> Any:
    now = time.time()
    async with _cache_lock:
        entry = _cache.get(url)
        if entry and now - entry["ts"] < CACHE_TTL:
            return entry["data"]
    client = await get_client()
    try:
        resp = await client.get(url)
    except httpx.RequestError as e:
        raise HTTPException(status_code=502, detail=f"Upstream request failed: {e}")
    if resp.status_code == 200:
        try:
            data = resp.json()
        except Exception:
            raise HTTPException(status_code=502, detail="Invalid JSON from upstream")
        async with _cache_lock:
            _cache[url] = {"ts": time.time(), "data": data}
        return data
    elif resp.status_code == 404:
        raise HTTPException(status_code=404, detail=f"Upstream resource not found: {url}")
    else:
        raise HTTPException(
            status_code=resp.status_code,
            detail=f"Upstream returned {resp.status_code}: {resp.text[:300]}",
        )


def upstream(path: str) -> str:
    # Ensure no double slashes
    return f"{WORLD_CUP_BASE_URL.rstrip('/')}/{path.lstrip('/')}"


@app.get("/")
async def root():
    return {"message": "WorldCup Proxy API", "upstream": WORLD_CUP_BASE_URL}


@app.get("/teams")
async def get_teams():
    url = upstream("teams")
    return await cached_fetch_json(url)


@app.get("/teams/{team_id}")
async def get_team(team_id: str):
    url = upstream(f"teams/{team_id}")
    return await cached_fetch_json(url)


@app.get("/matches")
async def get_matches():
    url = upstream("matches")
    return await cached_fetch_json(url)


@app.get("/matches/{match_id}")
async def get_match(match_id: str):
    url = upstream(f"matches/{match_id}")
    return await cached_fetch_json(url)


@app.get("/schedule")
async def get_schedule():
    url = upstream("schedule")
    return await cached_fetch_json(url)


@app.get("/stadiums")
async def get_stadiums():
    url = upstream("stadiums")
    return await cached_fetch_json(url)


@app.get("/standings")
async def get_standings():
    url = upstream("standings")
    return await cached_fetch_json(url)


# Health-check
@app.get("/health")
async def health():
    return {"status": "ok"}
