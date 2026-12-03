"""
Reusable FastAPI integration points for RateLimiter.

Two ways to use it, both shown in the demo app (app/main.py):

1. `@rate_limit(limiter, limit=5, window_seconds=10)` -- a decorator you
   put directly on a route function, for per-route limits.

2. `RateLimitMiddleware` -- an ASGI middleware you install once on the
   app for a blanket, app-wide default limit (routes can still opt out
   or use their own decorator for a stricter limit).

Both identify the caller the same way: the request's client IP by
default (`key_func`), overridable if you want to key by API key, user
id, etc.
"""
from __future__ import annotations

import functools
import time
from typing import Awaitable, Callable, Optional

from fastapi import Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from .limiter import RateLimiter, RateLimitResult

KeyFunc = Callable[[Request], str]


def default_key_func(request: Request) -> str:
    """Identify the caller by IP address (falls back to 'unknown')."""
    if request.client:
        return request.client.host
    return "unknown"


def _rate_limit_headers(result: RateLimitResult) -> dict:
    return {
        "X-RateLimit-Limit": str(result.limit),
        "X-RateLimit-Remaining": str(result.remaining),
        "X-RateLimit-Reset": str(int(result.reset_at_ms / 1000)),
    }


def rate_limit(
    limiter: RateLimiter,
    limit: int,
    window_seconds: float,
    key_func: KeyFunc = default_key_func,
    key_prefix: Optional[str] = None,
    on_decision=None,
):
    """
    Decorator for FastAPI route handlers that enforces a per-route,
    per-client limit, e.g.:

        @app.get("/search")
        @rate_limit(limiter, limit=5, window_seconds=10)
        async def search(request: Request):
            ...

    The wrapped function MUST accept the `Request` object (either as a
    positional/keyword arg named `request`, standard for FastAPI).

    `on_decision`, if given, is called with the RateLimitResult after
    every check -- used by the demo app to feed the live dashboard.
    """

    def decorator(func: Callable[..., Awaitable]):
        route_name = key_prefix or func.__name__

        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            request: Optional[Request] = kwargs.get("request")
            if request is None:
                for arg in args:
                    if isinstance(arg, Request):
                        request = arg
                        break
            if request is None:
                raise RuntimeError(
                    "@rate_limit requires the route to take a `request: Request` argument"
                )

            client_key = key_func(request)
            full_key = f"{route_name}:{client_key}"
            result = limiter.check(full_key, limit, window_seconds)

            if on_decision:
                on_decision(route_name, client_key, result)

            if not result.allowed:
                retry_after = max(0, (result.reset_at_ms - int(time.time() * 1000)) / 1000)
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": "rate_limited",
                        "detail": (
                            f"Rate limit exceeded: {result.limit} requests / "
                            f"{window_seconds}s. Try again in {retry_after:.2f}s."
                        ),
                        "limit": result.limit,
                        "remaining": result.remaining,
                        "retry_after_seconds": round(retry_after, 2),
                    },
                    headers={**_rate_limit_headers(result), "Retry-After": str(int(retry_after) + 1)},
                )

            raw_result = await func(*args, **kwargs)
            # Route handlers commonly just `return {...}` and let FastAPI
            # serialize it; wrap that in a real Response so we can attach
            # quota headers. If the handler already returned a Response
            # (e.g. a custom JSONResponse/StreamingResponse), use it as-is.
            if isinstance(raw_result, Response):
                response = raw_result
            else:
                response = JSONResponse(content=jsonable_encoder(raw_result))
            for k, v in _rate_limit_headers(result).items():
                response.headers[k] = v
            return response

        return wrapper

    return decorator


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    App-wide ASGI middleware version, for a blanket default limit applied
    to every request that doesn't already have a route-level decorator.

    Usage:
        app.add_middleware(
            RateLimitMiddleware,
            limiter=limiter,
            limit=100,
            window_seconds=60,
        )
    """

    def __init__(
        self,
        app: ASGIApp,
        limiter: RateLimiter,
        limit: int,
        window_seconds: float,
        key_func: KeyFunc = default_key_func,
        exempt_paths: Optional[set[str]] = None,
        on_decision=None,
    ):
        super().__init__(app)
        self.limiter = limiter
        self.limit = limit
        self.window_seconds = window_seconds
        self.key_func = key_func
        self.exempt_paths = exempt_paths or set()
        self.on_decision = on_decision

    async def dispatch(self, request: Request, call_next):
        if request.url.path in self.exempt_paths:
            return await call_next(request)

        client_key = self.key_func(request)
        full_key = f"__global__:{client_key}"
        result = self.limiter.check(full_key, self.limit, self.window_seconds)

        if self.on_decision:
            self.on_decision("__global__", client_key, result)

        if not result.allowed:
            retry_after = max(0, (result.reset_at_ms - int(time.time() * 1000)) / 1000)
            return JSONResponse(
                status_code=429,
                content={
                    "error": "rate_limited",
                    "detail": f"Global rate limit exceeded: {self.limit}/{self.window_seconds}s",
                    "retry_after_seconds": round(retry_after, 2),
                },
                headers={**_rate_limit_headers(result), "Retry-After": str(int(retry_after) + 1)},
            )

        response = await call_next(request)
        for k, v in _rate_limit_headers(result).items():
            response.headers[k] = v
        return response
