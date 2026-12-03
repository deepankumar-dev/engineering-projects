"""LLM adapter interface + the one place retries, timeouts and fallback live.

Adapters do a single HTTP call and know nothing about retries. Everything
policy-like is in `generate_structured`, so a fallback is just another entry in the provider list.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """A provider call failed (transport, quota, auth, blocked)."""


class LLMQuotaExhausted(LLMError):
    """A DAILY quota is used up. Waiting seconds cannot fix it, so there is no backoff: the chain moves on."""


class LLMBudgetExceeded(LLMError):
    """The orchestrator's per-run call budget is spent; no further request is sent."""


class AllProvidersFailed(LLMError):
    """Every provider in the chain failed; `details` has one line per attempt."""

    def __init__(self, details: list[str]) -> None:
        super().__init__("all LLM providers failed:\n" + "\n".join(details))
        self.details = details


class LLMProvider(Protocol):
    name: str

    def generate(self, prompt: str, timeout_sec: float) -> str:
        """Return the model's raw text (JSON). Raise LLMError on any provider failure."""
        ...


_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)


def _parse(raw: str, schema: type[T]) -> T:
    text = raw.strip()
    if m := _FENCE.match(text):  # models sometimes wrap JSON in a code fence
        text = m.group(1)
    return schema.model_validate_json(text)


def _brief(err: Exception) -> str:
    """Short, content-free description of why an answer was invalid (fed back to the model)."""
    if isinstance(err, ValidationError):
        parts = []
        for e in err.errors(include_url=False, include_input=False)[:5]:
            loc = ".".join(str(p) for p in e["loc"])
            parts.append(f"{loc + ': ' if loc else ''}{e['msg']}")
        return "; ".join(parts)
    if isinstance(err, json.JSONDecodeError):
        return f"not valid JSON ({err.msg})"
    return str(err)[:300]


def generate_structured(
    providers: Sequence[LLMProvider],
    prompt: str,
    schema: type[T],
    *,
    max_retries: int,
    timeout_sec: float,
    check: Callable[[T], None] | None = None,
) -> tuple[T, str]:
    """Ask providers in order until one returns a valid `schema` object.

    Returns (object, provider_name). Per provider:
    - provider error (quota, timeout, auth): give up on it, try the next one
    - invalid answer (bad JSON, fails schema, or `check` raises ValueError): retry
      up to `max_retries` times, telling the model what was wrong
    """
    full_prompt = (
        f"{prompt}\n\nRespond with ONLY a JSON object matching this JSON Schema, no prose:\n"
        f"{json.dumps(schema.model_json_schema())}"
    )
    details: list[str] = []
    for provider in providers:
        attempt_prompt = full_prompt
        for attempt in range(max_retries + 1):
            try:
                raw = provider.generate(attempt_prompt, timeout_sec)
            except LLMError as e:
                details.append(f"{provider.name}: {e}")
                break  # next provider
            try:
                obj = _parse(raw, schema)
                if check is not None:
                    check(obj)
                return obj, provider.name
            except (ValidationError, ValueError) as e:  # ValidationError is a ValueError too
                why = _brief(e)
                details.append(f"{provider.name} attempt {attempt + 1}: invalid answer: {why}")
                attempt_prompt = (
                    f"{full_prompt}\n\nYour previous answer was rejected: {why}\nReturn corrected JSON only."
                )
    raise AllProvidersFailed(details)
