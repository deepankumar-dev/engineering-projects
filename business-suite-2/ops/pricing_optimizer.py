"""#61 Pricing optimizer: suggests a price from cost, competitor prices and a
demand-elasticity estimate — the standard "find the revenue-maximizing point
on the demand curve" approach with linear elasticity."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PriceRecommendation:
    recommended_price: float
    min_viable_price: float
    competitor_avg: float
    expected_demand_at_recommended: float


def demand_at_price(price: float, reference_price: float, reference_demand: float, elasticity: float) -> float:
    """elasticity is the price elasticity of demand (negative for normal goods).
    % change in demand = elasticity * % change in price."""
    pct_price_change = (price - reference_price) / reference_price
    pct_demand_change = elasticity * pct_price_change
    return max(0.0, reference_demand * (1 + pct_demand_change))


def optimize_price(cost: float, reference_price: float, reference_demand: float, elasticity: float,
                    competitor_prices: list[float], min_margin_pct: float = 15.0,
                    search_range_pct: float = 30.0, steps: int = 60) -> PriceRecommendation:
    min_viable_price = cost * (1 + min_margin_pct / 100)
    low = reference_price * (1 - search_range_pct / 100)
    high = reference_price * (1 + search_range_pct / 100)
    step = (high - low) / steps

    best_price, best_revenue = min_viable_price, -1.0
    for i in range(steps + 1):
        price = low + i * step
        if price < min_viable_price:
            continue
        demand = demand_at_price(price, reference_price, reference_demand, elasticity)
        revenue = price * demand
        if revenue > best_revenue:
            best_revenue, best_price = revenue, price

    competitor_avg = sum(competitor_prices) / len(competitor_prices) if competitor_prices else reference_price
    return PriceRecommendation(
        recommended_price=round(best_price, 2),
        min_viable_price=round(min_viable_price, 2),
        competitor_avg=round(competitor_avg, 2),
        expected_demand_at_recommended=round(demand_at_price(best_price, reference_price, reference_demand, elasticity), 1),
    )
