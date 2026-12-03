"""Builds the configured provider chain."""

from __future__ import annotations

from reelfactory.providers.llm.base import LLMError, LLMProvider
from reelfactory.providers.llm.gemini import GeminiProvider
from reelfactory.providers.llm.groq import GroqProvider
from reelfactory.settings import Settings

SUPPORTED = ("gemini", "groq")


def build_providers(settings: Settings) -> list[LLMProvider]:
    """Each entry is `name` (model from llm.models) or `name:model` (explicit model).

    The same provider may appear twice with different models, e.g. a second Gemini
    model as a fallback when the first is overloaded (HTTP 503) or rate-limited.
    A provider whose key is missing makes the build fail loudly (never silently skipped:
    a chain that quietly shrinks would also quietly weaken the independent verifier).
    """
    chain: list[LLMProvider] = []
    seen: set[str] = set()
    for spec in settings.llm.providers:
        name, _, model = spec.partition(":")
        if name not in SUPPORTED:
            raise LLMError(f"unknown LLM provider {spec!r} in settings (supported: {', '.join(SUPPORTED)})")
        model = model or settings.llm.models.get(name, "")
        if not model:
            raise LLMError(f"no model for {spec!r}: set llm.models.{name} or write {name}:<model>")
        key = f"{name}:{model}"
        if key in seen:
            raise LLMError(f"LLM provider {spec!r} repeats model {model!r}; a fallback must differ")
        seen.add(key)
        if name == "gemini":
            chain.append(GeminiProvider(model=model))
        else:
            chain.append(GroqProvider(model=model, quota_markers=settings.llm.groq_quota_markers))
    return chain
