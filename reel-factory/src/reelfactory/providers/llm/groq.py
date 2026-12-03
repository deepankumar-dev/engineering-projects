"""Groq adapter (OpenAI-compatible chat completions).

Read from Groq's docs on 2026-10-14 (via a page summary, so re-check): POST
https://api.groq.com/openai/v1/chat/completions, `Authorization: Bearer <key>`, and
`response_format: {"type": "json_object"}` for JSON mode. NOT documented there, so UNVERIFIED:
how a DAILY limit reply (RPD/TPD) differs from a per-minute one. `quota_markers` (config) are
guesses at that wording; adjust them after seeing a real reply. Free-tier limits: see the
limits page in your own Groq console.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence

import httpx

from reelfactory.providers.http import MAX_TRIES, retryable, send_with_backoff
from reelfactory.providers.llm.base import LLMError, LLMQuotaExhausted

_URL = "https://api.groq.com/openai/v1/chat/completions"


def _detail(resp: httpx.Response, key: str) -> str:
    try:
        err = resp.json()["error"]
        text = f"{err.get('type', '')}: {err.get('message', '')}"
    except (KeyError, TypeError, ValueError, AttributeError):
        text = resp.text
    return repr(text.replace(key, "[redacted]")[:200]) if text.strip(": ") else ""


class GroqProvider:
    def __init__(
        self,
        model: str,
        quota_markers: Sequence[str] = (),
        api_key: str | None = None,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        key = api_key or os.environ.get("GROQ_API_KEY", "")
        if not key:
            raise LLMError("GROQ_API_KEY is not set")
        self._key = key
        self._model = model
        self._markers = [m.lower() for m in quota_markers if m.strip()]
        self.name = f"groq:{model}"
        self._client = client or httpx.Client()
        self._sleep = sleep

    def _is_quota(self, resp: httpx.Response) -> bool:
        if resp.status_code != 429 or not self._markers:
            return False
        text = resp.text.lower()
        return any(m in text for m in self._markers)

    def generate(self, prompt: str, timeout_sec: float) -> str:
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0.3,
        }
        try:
            resp = send_with_backoff(
                lambda: self._client.post(
                    _URL, json=body, headers={"Authorization": f"Bearer {self._key}"}, timeout=timeout_sec
                ),
                sleep=self._sleep,
                is_quota=self._is_quota,
            )
        except httpx.HTTPError as e:
            raise LLMError(f"transport error: {type(e).__name__}") from e

        if self._is_quota(resp):
            raise LLMQuotaExhausted(f"daily quota used up: {_detail(resp, self._key)}".rstrip())
        if retryable(resp.status_code):
            raise LLMError(
                f"HTTP {resp.status_code} (rate limit/server error) after {MAX_TRIES} tries: "
                f"{_detail(resp, self._key)}".rstrip()
            )
        if resp.status_code >= 400:
            detail = _detail(resp, self._key)
            raise LLMError(f"HTTP {resp.status_code} (check key / model name / request) {detail}".rstrip())
        try:
            return str(resp.json()["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError) as e:
            raise LLMError("response had no usable text") from e
