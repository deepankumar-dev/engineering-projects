"""Text normalization for the "evidence must appear in the source" check.

Without this, harmless differences (curly vs straight quotes, non-breaking
spaces, double spaces) would make real evidence look fabricated.
"""

from __future__ import annotations

import re
import unicodedata

_QUOTES = str.maketrans({"‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"'})
_DASHES = str.maketrans({"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-"})
_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    """NFKC, unify quotes and dashes, collapse all whitespace. Case is preserved."""
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).translate(_DASHES)
    return _WS.sub(" ", text).strip()


def evidence_in_source(evidence: str, source_norm: str, min_chars: int) -> bool:
    """True if `evidence` (normalized) is a substring of the already-normalized source."""
    ev = normalize(evidence)
    return len(ev) >= min_chars and ev in source_norm


def numbers_in(text: str) -> set[str]:
    """Digit runs in text, with thousands separators removed ('1,000' -> '1000')."""
    return set(re.findall(r"\d+", text.replace(",", "")))
