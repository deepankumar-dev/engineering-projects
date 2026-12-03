"""#22 Tax-loss harvesting assistant + capital gains calculator for Indian
equity tax rules. Rates are parameters (not hardcoded forever) because Indian
capital gains rules change with the Union Budget — defaults reflect the
FY2024-25 rules (LTCG 12.5% above Rs 1.25L exemption, STCG 20% on listed
equity); update the defaults when rules change rather than trusting them blindly.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class Position:
    symbol: str
    buy_date: date
    buy_price: float
    quantity: int
    current_price: float

    @property
    def holding_days(self) -> int:
        return (date.today() - self.buy_date).days

    @property
    def is_long_term(self) -> bool:
        return self.holding_days > 365

    @property
    def unrealized_pnl(self) -> float:
        return (self.current_price - self.buy_price) * self.quantity


def find_harvestable_losses(positions: list[Position]) -> list[Position]:
    return sorted([p for p in positions if p.unrealized_pnl < 0], key=lambda p: p.unrealized_pnl)


def capital_gains_tax(positions: list[Position], ltcg_exemption: float = 125_000.0,
                       ltcg_rate_pct: float = 12.5, stcg_rate_pct: float = 20.0) -> dict:
    ltcg_gains = sum(p.unrealized_pnl for p in positions if p.is_long_term and p.unrealized_pnl > 0)
    ltcg_losses = sum(p.unrealized_pnl for p in positions if p.is_long_term and p.unrealized_pnl < 0)
    stcg_gains = sum(p.unrealized_pnl for p in positions if not p.is_long_term and p.unrealized_pnl > 0)
    stcg_losses = sum(p.unrealized_pnl for p in positions if not p.is_long_term and p.unrealized_pnl < 0)

    net_ltcg = max(0.0, ltcg_gains + ltcg_losses)
    net_stcg = max(0.0, stcg_gains + stcg_losses)
    taxable_ltcg = max(0.0, net_ltcg - ltcg_exemption)

    ltcg_tax = taxable_ltcg * ltcg_rate_pct / 100
    stcg_tax = net_stcg * stcg_rate_pct / 100

    return {
        "net_ltcg": round(net_ltcg, 2), "net_stcg": round(net_stcg, 2),
        "taxable_ltcg_after_exemption": round(taxable_ltcg, 2),
        "ltcg_tax": round(ltcg_tax, 2), "stcg_tax": round(stcg_tax, 2),
        "total_tax": round(ltcg_tax + stcg_tax, 2),
    }


def suggest_harvest_amount(positions: list[Position], target_offset: float) -> list[Position]:
    """Greedily pick losing positions (largest loss first) until their combined
    loss covers target_offset (e.g. offset an upcoming gain)."""
    losers = find_harvestable_losses(positions)
    selected, running_total = [], 0.0
    for p in losers:
        if running_total <= -target_offset:
            break
        selected.append(p)
        running_total += p.unrealized_pnl
    return selected
