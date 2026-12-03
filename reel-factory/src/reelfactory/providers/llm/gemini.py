"""Gemini adapter (Google Generative Language REST API).

VERIFY against Google's current docs before relying on this: the endpoint,
the model name (config: llm.models.gemini), `responseMimeType` support, and
the free-tier rate/daily limits. None of that is assumed to be stable.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable

import httpx

from reelfactory.providers.http import MAX_TRIES, retryable, send_with_backoff
from reelfactory.providers.llm.base import LLMError

_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _detail(resp: httpx.Response, key: str) -> str:
    """Google's own reason (e.g. 'UNAVAILABLE: model is overloaded'), short, escaped, key redacted."""
    try:
        err = resp.json()["error"]
        text = f"{err.get('status', '')}: {err.get('message', '')}"
    except (KeyError, TypeError, ValueError, AttributeError):
        text = resp.text
    return repr(text.replace(key, "[redacted]")[:200]) if text.strip(": ") else ""


class GeminiProvider:
    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,  # injectable so tests don't really wait
    ) -> None:
        key = api_key or os.environ.get("GEMINI_API_KEY", "")
        if not key:
            raise LLMError("GEMINI_API_KEY is not set")
        self._key = key
        self._model = model
        self.name = f"gemini:{model}"  # recorded as provenance, so a fallback model is visible
        self._client = client or httpx.Client()
        self._sleep = sleep

    def generate(self, prompt: str, timeout_sec: float) -> str:
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
        }
        try:
            # Key goes in a header, not the URL, so it can't leak into logs.
            resp = send_with_backoff(
                lambda: self._client.post(
                    f"{_BASE}/{self._model}:generateContent",
                    json=body,
                    headers={"x-goog-api-key": self._key},
                    timeout=timeout_sec,
                ),
                sleep=self._sleep,
            )
        except httpx.HTTPError as e:
            raise LLMError(f"transport error: {type(e).__name__}") from e

        if retryable(resp.status_code):
            detail = _detail(resp, self._key)
            raise LLMError(
                f"HTTP {resp.status_code} (quota/server error) after {MAX_TRIES} tries: {detail}".rstrip()
            )
        if resp.status_code >= 400:
            detail = _detail(resp, self._key)
            raise LLMError(f"HTTP {resp.status_code} (check key / model name / request) {detail}".rstrip())
        try:
            return str(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
        except (KeyError, IndexError, TypeError, ValueError) as e:
            # e.g. the response was blocked by safety filters and has no candidates
            raise LLMError("response had no usable text (possibly blocked)") from e
