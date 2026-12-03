"""#31 Moat and competitive analysis: scores how many of the classic
competitive-moat categories (brand, network effects, switching costs, cost
advantage, patents/regulation) are evidenced in a text corpus (filings, news,
concalls). Keyword-based, not an LLM read — this is the extension point:
swap `score_moat` for an LLM call over the same text for a qualitative
narrative instead of a category score.
"""
from __future__ import annotations

from dataclasses import dataclass

MOAT_CATEGORIES = {
    "brand": ["brand loyalty", "trusted brand", "market leader", "premium brand", "brand recall"],
    "network_effects": ["network effect", "platform", "marketplace", "ecosystem", "more users"],
    "switching_costs": ["switching cost", "long-term contract", "high retention", "sticky customer", "lock-in"],
    "cost_advantage": ["economies of scale", "lowest cost", "cost leadership", "scale advantage"],
    "regulatory_or_ip": ["patent", "license", "regulatory approval", "exclusive right", "intellectual property"],
}


@dataclass
class MoatScore:
    category_hits: dict[str, int]
    categories_present: list[str]
    moat_strength: str  # none, narrow, wide


def score_moat(text: str) -> MoatScore:
    lowered = text.lower()
    hits = {cat: sum(lowered.count(kw) for kw in keywords) for cat, keywords in MOAT_CATEGORIES.items()}
    present = [cat for cat, count in hits.items() if count > 0]

    if len(present) == 0:
        strength = "none"
    elif len(present) <= 2:
        strength = "narrow"
    else:
        strength = "wide"

    return MoatScore(category_hits=hits, categories_present=present, moat_strength=strength)
