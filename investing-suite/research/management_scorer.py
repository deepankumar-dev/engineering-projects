"""#37 Management quality scorer: combines track record, capital allocation
and compensation-alignment inputs into one score. Inputs are numbers you'd
pull from filings (ROCE history, buyback/dividend consistency, promoter pay
as % of profit) — this is the scoring formula, not a filings parser."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ManagementInputs:
    roce_history_pct: list[float]         # e.g. last 5 years
    capital_allocation_score: float        # 0-10, your own judgment of buyback/dividend/reinvestment discipline
    promoter_pledge_pct: float             # % of promoter holding pledged (lower is better)
    exec_pay_pct_of_profit: float          # top management compensation as % of net profit


def score_management(x: ManagementInputs) -> dict:
    avg_roce = sum(x.roce_history_pct) / len(x.roce_history_pct)
    roce_consistency = 1 - (max(x.roce_history_pct) - min(x.roce_history_pct)) / max(avg_roce, 1)

    roce_score = min(10, avg_roce / 3)                       # 30% ROCE -> 10/10
    consistency_score = max(0, min(10, roce_consistency * 10))
    pledge_score = max(0, 10 - x.promoter_pledge_pct / 5)     # every 5% pledged costs 1 point
    pay_score = max(0, 10 - max(0, x.exec_pay_pct_of_profit - 2) * 2)  # penalize pay above 2% of profit

    weighted = (0.35 * roce_score + 0.2 * consistency_score + 0.25 * pledge_score
                + 0.1 * pay_score + 0.1 * x.capital_allocation_score)

    return {
        "overall_score": round(weighted, 2),
        "avg_roce_pct": round(avg_roce, 2),
        "roce_score": round(roce_score, 2),
        "consistency_score": round(consistency_score, 2),
        "pledge_score": round(pledge_score, 2),
        "pay_score": round(pay_score, 2),
        "rating": "strong" if weighted >= 7 else "average" if weighted >= 4 else "weak",
    }
