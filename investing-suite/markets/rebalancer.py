"""#23 Portfolio rebalancing tool: suggests buy/sell trades to return to a
target allocation."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RebalanceTrade:
    symbol: str
    action: str  # BUY or SELL
    amount: float


def suggest_rebalance(holdings_value: dict[str, float], target_weights_pct: dict[str, float],
                       tolerance_pct: float = 2.0) -> list[RebalanceTrade]:
    total_value = sum(holdings_value.values())
    if abs(sum(target_weights_pct.values()) - 100) > 0.01:
        raise ValueError("target_weights_pct must sum to 100")

    trades = []
    for symbol, target_pct in target_weights_pct.items():
        current_value = holdings_value.get(symbol, 0.0)
        current_pct = 100 * current_value / total_value if total_value else 0.0
        target_value = total_value * target_pct / 100
        drift_pct = current_pct - target_pct

        if abs(drift_pct) <= tolerance_pct:
            continue
        delta = target_value - current_value
        trades.append(RebalanceTrade(symbol=symbol, action="BUY" if delta > 0 else "SELL", amount=round(abs(delta), 2)))
    return trades
