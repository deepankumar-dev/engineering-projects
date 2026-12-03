"""#21 SIP and goal calculator: inflation-adjusted future value plus a Monte
Carlo range around the deterministic projection to show plausible outcomes."""
from __future__ import annotations

import random
from dataclasses import dataclass


def sip_future_value(monthly_investment: float, annual_return_pct: float, years: float) -> float:
    r = annual_return_pct / 100 / 12
    n = int(years * 12)
    if r == 0:
        return round(monthly_investment * n, 2)
    fv = monthly_investment * (((1 + r) ** n - 1) / r) * (1 + r)
    return round(fv, 2)


def inflation_adjusted_goal(target_amount_today: float, inflation_pct: float, years: float) -> float:
    return round(target_amount_today * (1 + inflation_pct / 100) ** years, 2)


def required_sip_for_goal(goal_amount: float, annual_return_pct: float, years: float) -> float:
    r = annual_return_pct / 100 / 12
    n = int(years * 12)
    if n == 0:
        return goal_amount
    if r == 0:
        return round(goal_amount / n, 2)
    factor = (((1 + r) ** n - 1) / r) * (1 + r)
    return round(goal_amount / factor, 2)


@dataclass
class MonteCarloResult:
    p10: float
    p50: float
    p90: float
    mean: float


def monte_carlo_sip(monthly_investment: float, years: float, expected_annual_return_pct: float,
                     annual_volatility_pct: float, simulations: int = 2000, seed: int = 42) -> MonteCarloResult:
    rng = random.Random(seed)
    months = int(years * 12)
    mu_monthly = expected_annual_return_pct / 100 / 12
    sigma_monthly = annual_volatility_pct / 100 / (12 ** 0.5)

    outcomes = []
    for _ in range(simulations):
        corpus = 0.0
        for _ in range(months):
            monthly_return = rng.gauss(mu_monthly, sigma_monthly)
            corpus = (corpus + monthly_investment) * (1 + monthly_return)
        outcomes.append(corpus)

    outcomes.sort()

    def percentile(p):
        idx = min(len(outcomes) - 1, int(p * len(outcomes)))
        return round(outcomes[idx], 2)

    return MonteCarloResult(
        p10=percentile(0.10), p50=percentile(0.50), p90=percentile(0.90),
        mean=round(sum(outcomes) / len(outcomes), 2),
    )
