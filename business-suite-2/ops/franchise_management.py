"""#64 Franchise management: compares performance across locations against
the network average, flagging under/over performers."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LocationPerformance:
    location_name: str
    monthly_revenue: float
    monthly_costs: float

    @property
    def profit(self) -> float:
        return self.monthly_revenue - self.monthly_costs

    @property
    def margin_pct(self) -> float:
        return round(100 * self.profit / self.monthly_revenue, 2) if self.monthly_revenue else 0.0


def compare_locations(locations: list[LocationPerformance]) -> dict:
    avg_revenue = sum(l.monthly_revenue for l in locations) / len(locations)
    avg_margin = sum(l.margin_pct for l in locations) / len(locations)

    ranked = sorted(locations, key=lambda l: l.profit, reverse=True)
    underperformers = [l.location_name for l in locations if l.margin_pct < avg_margin - 5]
    overperformers = [l.location_name for l in locations if l.margin_pct > avg_margin + 5]

    return {
        "network_avg_revenue": round(avg_revenue, 2),
        "network_avg_margin_pct": round(avg_margin, 2),
        "ranked_by_profit": [l.location_name for l in ranked],
        "underperformers": underperformers,
        "overperformers": overperformers,
    }
