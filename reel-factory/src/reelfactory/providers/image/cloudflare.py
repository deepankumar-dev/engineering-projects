"""Cloudflare Workers AI adapter (FLUX.1 schnell).

Facts the project owner verified against Cloudflare's docs: model @cf/black-forest-labs/flux-1-schnell via
accounts/{id}/ai/run/{model}, Bearer token, request body is ONLY `prompt` and `steps` (there is no
width/height), the picture comes back base64 in `image`, free quota is 10,000 neurons/day (reset 00:00 UTC).

NOT verified (so handled defensively; see config/settings.yaml images.cloudflare):
- whether the reply wraps the picture as top-level `image` or as `result.image`: both are accepted and
  `last_response_shape` records which one a real call returned (the live test prints it);
- the wording of the daily-quota error: `quota_markers` in config decides what counts as "quota used up".
"""

from __future__ import annotations

import base64
import binascii
import os
import re
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import httpx

from reelfactory.providers.http import MAX_TRIES, retryable, send_with_backoff
from reelfactory.providers.image.base import ImageError, QuotaExhausted, next_utc_midnight

_BASE = "https://api.cloudflare.com/client/v4/accounts"


class CloudflareImageProvider:
    def __init__(
        self,
        *,
        model: str,
        steps: int,
        quota_markers: Sequence[str],
        timeout_sec: float,
        account_id: str | None = None,
        api_token: str | None = None,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        account = account_id or os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
        token = api_token or os.environ.get("CLOUDFLARE_API_TOKEN", "")
        if not account or not token:
            raise ImageError("CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN must both be set")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", account):  # it goes into the URL path
            raise ImageError("CLOUDFLARE_ACCOUNT_ID contains unexpected characters")
        self._account, self._token = account, token
        self._model, self._steps = model, steps
        self._markers = [m.lower() for m in quota_markers if m.strip()]
        self._timeout = timeout_sec
        self._client = client or httpx.Client()
        self._sleep, self._now = sleep, now
        self.name = f"cloudflare:{model}"
        self.last_response_shape = ""  # "top-level image" | "result.image" | "raw image bytes"

    # --- errors ---

    def _is_quota(self, resp: httpx.Response) -> bool:
        if resp.status_code < 400:
            return False
        text = resp.text.lower()
        return any(m in text for m in self._markers)

    def _detail(self, resp: httpx.Response) -> str:
        """Cloudflare's own reason, short, escaped, token redacted."""
        try:
            errors = resp.json()["errors"]
            text = "; ".join(f"{e.get('code', '')}: {e.get('message', '')}" for e in errors[:3])
        except (KeyError, TypeError, ValueError, AttributeError):
            text = resp.text
        return repr(text.replace(self._token, "[redacted]")[:200]) if text.strip(": ") else ""

    # --- the call ---

    def generate(self, prompt: str, *, variant: int) -> bytes:
        # `variant` is not sent: the request takes only prompt and steps. A different variant already
        # means a different prompt (see imageprompt.compose_prompt).
        url = f"{_BASE}/{self._account}/ai/run/{self._model}"
        body = {"prompt": prompt, "steps": self._steps}
        try:
            resp = send_with_backoff(
                lambda: self._client.post(
                    url, json=body, headers={"Authorization": f"Bearer {self._token}"}, timeout=self._timeout
                ),
                sleep=self._sleep,
                is_quota=self._is_quota,
            )
        except httpx.HTTPError as e:
            raise ImageError(f"transport error: {type(e).__name__}") from e

        if self._is_quota(resp):
            raise QuotaExhausted(self.name, next_utc_midnight(self._now()), self._detail(resp))
        if retryable(resp.status_code):
            raise ImageError(
                f"HTTP {resp.status_code} (rate limit/server error) after {MAX_TRIES} tries: "
                f"{self._detail(resp)}".rstrip()
            )
        if resp.status_code >= 400:
            raise ImageError(
                f"HTTP {resp.status_code} (check token / account id / model / prompt): "
                f"{self._detail(resp)}".rstrip()
            )
        return self._extract(resp)

    def _extract(self, resp: httpx.Response) -> bytes:
        if resp.headers.get("content-type", "").startswith("image/"):
            self.last_response_shape = "raw image bytes"
            return resp.content
        try:
            payload = resp.json()
        except ValueError as e:
            raise ImageError("reply is not JSON and not an image") from e
        if not isinstance(payload, dict):
            raise ImageError("reply JSON is not an object")
        if payload.get("success") is False:
            raise ImageError(f"Cloudflare reported failure: {self._detail(resp)}")
        result = payload.get("result")
        if isinstance(payload.get("image"), str):
            encoded, self.last_response_shape = payload["image"], "top-level image"
        elif isinstance(result, dict) and isinstance(result.get("image"), str):
            encoded, self.last_response_shape = result["image"], "result.image"
        else:
            raise ImageError("reply has neither `image` nor `result.image`")
        try:
            return base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as e:
            raise ImageError("`image` is not valid base64") from e
