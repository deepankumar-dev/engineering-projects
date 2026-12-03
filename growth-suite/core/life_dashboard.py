"""#100 Life dashboard: brings health, finance, learning and relationships
into one weekly review with a single balance score."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LifeDomainScore:
    domain: str
    score_0_10: float
    note: str = ""


def weekly_review(scores: list[LifeDomainScore]) -> dict:
    if not scores:
        raise ValueError("scores is empty")
    overall = round(sum(s.score_0_10 for s in scores) / len(scores), 2)
    weakest = min(scores, key=lambda s: s.score_0_10)
    strongest = max(scores, key=lambda s: s.score_0_10)
    imbalance = round(strongest.score_0_10 - weakest.score_0_10, 2)

    return {
        "overall_balance_score": overall,
        "by_domain": {s.domain: s.score_0_10 for s in scores},
        "weakest_domain": weakest.domain,
        "strongest_domain": strongest.domain,
        "imbalance": imbalance,
        "focus_suggestion": (
            f"'{weakest.domain}' is your lowest-scoring area this week ({weakest.score_0_10}/10) — "
            f"worth one small deliberate action there before next review."
            if imbalance >= 3 else
            "Your domains are reasonably balanced this week."
        ),
    }
