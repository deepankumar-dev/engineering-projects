"""#63 Business health dashboard: a single 0-100 score blending revenue growth,
margin, cash runway and churn into one number, plus the component breakdown."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class HealthInputs:
    revenue_growth_pct: float
    gross_margin_pct: float
    cash_runway_months: float
    monthly_churn_pct: float


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def compute_health_score(x: HealthInputs) -> dict:
    growth_score = _clamp(50 + x.revenue_growth_pct * 2)          # 0% growth -> 50, +25% -> 100
    margin_score = _clamp(x.gross_margin_pct * 1.5)                 # 67% margin -> 100
    runway_score = _clamp(x.cash_runway_months * 100 / 12)          # 12 months runway -> 100
    churn_score = _clamp(100 - x.monthly_churn_pct * 20)            # 5% monthly churn -> 0

    overall = round(0.3 * growth_score + 0.25 * margin_score + 0.25 * runway_score + 0.2 * churn_score, 1)

    return {
        "overall_score": overall,
        "growth_score": round(growth_score, 1),
        "margin_score": round(margin_score, 1),
        "runway_score": round(runway_score, 1),
        "churn_score": round(churn_score, 1),
        "rating": "healthy" if overall >= 70 else "watch" if overall >= 40 else "at risk",
    }
