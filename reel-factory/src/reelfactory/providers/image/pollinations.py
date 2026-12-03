"""Pollinations adapter. OFF by default (config: images.pollinations.enabled).

The project owner's note: anonymous requests are throttled to about one per 15 seconds, so this provider
waits `min_interval_sec` between requests. Width and height are requested explicitly.

NOT verified: current terms of use for the pictures, whether anonymous access still works, URL length
limits for long prompts, and whether it works from GitHub Actions addresses.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from urllib.parse import quote

import httpx

from reelfactory.providers.http import MAX_TRIES, retryable, send_with_backoff
from reelfactory.providers.image.base import ImageError


class PollinationsImageProvider:
    name = "pollinations"

    def __init__(
        self,
        *,
        base_url: str,
        width: int,
        height: int,
        min_interval_sec: float,
        timeout_sec: float,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._size = {"width": width, "height": height}
        self._interval = min_interval_sec
        self._timeout = timeout_sec
        self._client = client or httpx.Client(follow_redirects=True)
        self._sleep, self._clock = sleep, clock
        self._last_request: float | None = None

    def _throttle(self) -> None:
        if self._last_request is not None:
            wait = self._last_request + self._interval - self._clock()
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._clock()

    def generate(self, prompt: str, *, variant: int) -> bytes:
        # The variant is already part of the prompt text (imageprompt.compose_prompt).
        url = f"{self._base}/{quote(prompt, safe='')}"

        def send() -> httpx.Response:
            self._throttle()  # also before each retry, so retries respect the interval too
            return self._client.get(url, params=self._size, timeout=self._timeout)

        try:
            resp = send_with_backoff(
                send, sleep=self._sleep
            )  # no daily-quota detection: a 429 is a rate limit
        except httpx.HTTPError as e:
            raise ImageError(f"transport error: {type(e).__name__}") from e
        if retryable(resp.status_code):
            raise ImageError(f"HTTP {resp.status_code} (rate limit/server error) after {MAX_TRIES} tries")
        if resp.status_code >= 400:
            raise ImageError(f"HTTP {resp.status_code} from Pollinations")
        kind = resp.headers.get("content-type", "")
        if not kind.startswith("image/"):
            raise ImageError(f"reply is not an image (content-type {kind or 'missing'})")
        return resp.content
