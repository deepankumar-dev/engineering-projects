"""Loads config/wordlists.yaml (stopwords, negations, quantifiers, injection patterns)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from reelfactory.settings import DEFAULT_PATH, Settings


class WordLists(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # min_length=1 on each: an empty list would silently turn a safety check off.
    stopwords: list[str] = Field(min_length=1)
    negations: list[str] = Field(min_length=1)
    quantifiers: list[str] = Field(min_length=1)
    injection_patterns: list[str] = Field(min_length=1)

    @field_validator("*")
    @classmethod
    def _lowercase(cls, v: list[str]) -> list[str]:
        return [w.strip().lower() for w in v if w.strip()]


def load_wordlists(path: Path) -> WordLists:
    if not path.exists():
        raise FileNotFoundError(f"word lists file not found: {path}")
    return WordLists.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=4)
def _cached(filename: str) -> WordLists:
    return load_wordlists(DEFAULT_PATH.parent / filename)


def wordlists_for(settings: Settings) -> WordLists:
    return _cached(settings.fact_check.wordlists_file)
