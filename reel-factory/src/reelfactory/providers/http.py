"""Retry/backoff shared by every HTTP provider (LLM and image).

Free tiers enforce per-minute limits, so a 429 usually means "wait a bit", not "provider is down":
wait and retry before letting a fallback chain take over. A DAILY quota is different. Waiting a
few seconds cannot fix it, so callers pass `is_quota` and those responses come back immediately.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx

MAX_TRIES = 3  # total attempts, so at most 2 waits
BASE_WAIT_SEC = 2.0  # 2s, 4s, ... when the server gives no Retry-After
MAX_WAIT_SEC = 60.0  # cap on any single wait, even if Retry-After asks for more


def retryable(status: int) -> bool:
    return status == 429 or status >= 500


def wait_seconds(resp: httpx.Response, attempt: int) -> float:
    """Honor Retry-After (seconds form) if present, else exponential backoff; always capped."""
    header = resp.headers.get("retry-after", "").strip()
    try:
        return min(max(float(header), 0.0), MAX_WAIT_SEC)
    except ValueError:  # absent, or the HTTP-date form we don't parse
        return min(BASE_WAIT_SEC * (1 << (attempt - 1)), MAX_WAIT_SEC)


def send_with_backoff(
    send: Callable[[], httpx.Response],
    *,
    sleep: Callable[[float], None] = time.sleep,
    is_quota: Callable[[httpx.Response], bool] | None = None,
) -> httpx.Response:
    """Call `send` until it returns a non-retryable response or MAX_TRIES is used up.

    Returns the LAST response either way (the caller turns a still-failing one into its own error).
    A response `is_quota` recognises is returned at once, without waiting. Transport errors
    (httpx.HTTPError) are not retried here: they propagate to the caller.
    """
    resp = send()
    for attempt in range(1, MAX_TRIES):
        if is_quota is not None and is_quota(resp):
            return resp
        if not retryable(resp.status_code):
            return resp
        sleep(wait_seconds(resp, attempt))
        resp = send()
    return resp
