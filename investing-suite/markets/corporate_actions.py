"""#18 Corporate action tracker: dividends and stock splits (real data via
yfinance) with the portfolio impact for a given holding. Bonus issues are a
split under the hood (e.g. a 1:1 bonus shows as a 2:1 split ratio) so the
same split data covers both."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import yfinance as yf


@dataclass
class ActionImpact:
    date: str
    action_type: str
    detail: str
    cash_impact: float
    new_share_count: int | None = None


def fetch_actions(symbol: str) -> dict[str, pd.Series]:
    ticker = yf.Ticker(symbol)
    return {"dividends": ticker.dividends, "splits": ticker.splits}


def portfolio_impact(symbol: str, holding_qty: int, since: str | None = None) -> list[ActionImpact]:
    actions = fetch_actions(symbol)
    impacts = []

    dividends = actions["dividends"]
    if since:
        dividends = dividends[dividends.index >= pd.Timestamp(since, tz=dividends.index.tz)]
    for dt, amount in dividends.items():
        impacts.append(ActionImpact(
            date=dt.date().isoformat(), action_type="dividend",
            detail=f"Rs {amount:.2f} per share", cash_impact=round(amount * holding_qty, 2),
        ))

    splits = actions["splits"]
    if since:
        splits = splits[splits.index >= pd.Timestamp(since, tz=splits.index.tz)]
    running_qty = holding_qty
    for dt, ratio in splits.items():
        new_qty = int(running_qty * ratio)
        impacts.append(ActionImpact(
            date=dt.date().isoformat(), action_type="split/bonus",
            detail=f"ratio {ratio}:1", cash_impact=0.0, new_share_count=new_qty,
        ))
        running_qty = new_qty

    return sorted(impacts, key=lambda a: a.date)
