"""Blocked-term list (copyrighted characters, franchises, brands) for image prompts."""

from __future__ import annotations

import re
from pathlib import Path

from reelfactory.settings import DEFAULT_PATH, Settings
from reelfactory.textnorm import normalize


def load_blocked_terms(path: Path) -> list[str]:
    """Read terms, one per line. A missing or empty list is an error, never "nothing blocked"."""
    if not path.exists():
        raise FileNotFoundError(f"blocked terms file not found: {path}")
    terms = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not terms:
        raise ValueError(f"{path} has no terms; an empty blocklist would silently block nothing")
    return terms


def blocked_terms_for(settings: Settings) -> list[str]:
    return load_blocked_terms(DEFAULT_PATH.parent / settings.verify.blocked_terms_file)


def find_blocked(text: str, terms: list[str]) -> list[str]:
    """Terms present in `text` (case-insensitive, Unicode-normalized, whole words)."""
    haystack = normalize(text).casefold()
    found = []
    for term in terms:
        needle = normalize(term).casefold()
        # (?<!\w)/(?!\w) = whole-word match, so "Sonic" does not match "ultrasonic"
        if re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", haystack):
            found.append(term)
    return found
