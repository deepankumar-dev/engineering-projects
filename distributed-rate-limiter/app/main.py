"""
Demo FastAPI app showing the distributed rate limiter in action.

Endpoints:
  GET  /                    -> live dashboard (HTML, polls /api/dashboard/stats)
  GET  /api/dashboard/stats -> JSON snapshot for the dashboard
  GET  /api/search          -> demo endpoint, limit 5 requests / 10 seconds
  GET  /api/upload          -> demo endpoint, limit 3 requests / 20 seconds
  GET  /api/unlimited       -> demo endpoint with NO limiter, for contrast
  GET  /healthz             -> plain health check (exempt from limiting)

Run with:  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import collections
import time
from pathlib import Path
from typing import Deque, Dict

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ratelimiter import RateLimiter, rate_limit
from ratelimiter.backend import get_redis_client
from ratelimiter.limiter import RateLimitResult

# ---------------------------------------------------------------------------
# Redis connection (real Redis if reachable, fakeredis fallback otherwise)
# ---------------------------------------------------------------------------
redis_client, USING_REAL_REDIS = get_redis_client()
limiter = RateLimiter(redis_client)

BACKEND_NAME = "real Redis" if USING_REAL_REDIS else "fakeredis (in-memory demo fallback)"

# ---------------------------------------------------------------------------
# In-process event log + live "seen keys" registry, purely for the
# dashboard. This does NOT hold any rate-limiting state -- that all lives
# in Redis, as proven by `used_lua`/counts coming back from RateLimiter.
# ---------------------------------------------------------------------------
MAX_EVENTS = 200
recent_events: Deque[dict] = collections.deque(maxlen=MAX_EVENTS)
seen_keys: Dict[str, dict] = {}  # "route:client" -> latest info


def record_decision(route: str, client_key: str, result: RateLimitResult) -> None:
    full_key = f"{route}:{client_key}"
    event = {
        "ts": time.time(),
        "route": route,
        "client": client_key,
        "allowed": result.allowed,
        "count": result.count,
        "limit": result.limit,
        "remaining": result.remaining,
    }
    recent_events.appendleft(event)
    seen_keys[full_key] = {
        "route": route,
        "client": client_key,
        "count": result.count,
        "limit": result.limit,
        "remaining": result.remaining,
        "last_allowed": result.allowed,
        "updated_at": event["ts"],
    }


app = FastAPI(title="distributed-rate-limiter demo")

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def dashboard_page():
    return FileResponse(STATIC_DIR / "dashboard.html")


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "redis_backend": BACKEND_NAME}


@app.get("/api/dashboard/stats")
async def dashboard_stats():
    return JSONResponse(
        {
            "backend": BACKEND_NAME,
            "using_real_redis": USING_REAL_REDIS,
            "server_time": time.time(),
            "keys": sorted(seen_keys.values(), key=lambda k: -k["updated_at"]),
            "recent_events": list(recent_events),
        }
    )


@app.get("/api/search")
@rate_limit(limiter, limit=5, window_seconds=10, on_decision=record_decision)
async def search(request: Request):
    return {"endpoint": "search", "result": "here are your search results", "ts": time.time()}


@app.get("/api/upload")
@rate_limit(limiter, limit=3, window_seconds=20, on_decision=record_decision)
async def upload(request: Request):
    return {"endpoint": "upload", "result": "upload accepted", "ts": time.time()}


@app.get("/api/unlimited")
async def unlimited(request: Request):
    return {"endpoint": "unlimited", "result": "no limiter on this one", "ts": time.time()}

# --- fx3d: shared 3D/animation UI layer ---
def _fx3d_load():
    import sys, os
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        p = os.path.join(d, "_shared3d")
        if os.path.isdir(p):
            sys.path.insert(0, p)
            import fx3d
            return fx3d
        d = os.path.dirname(d)
try:
    _fx = _fx3d_load()
    _fx.install_asgi(app)
except Exception:
    pass
# --- end fx3d ---
