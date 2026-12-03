"""#25 Multi-asset tracker: unifies stocks, mutual funds/ETFs, gold, fixed
deposits and crypto into one net-worth view. Live prices for stocks/ETFs/gold
ETFs/crypto (all tradeable, so yfinance covers them); FDs are entered as a
fixed value with an accrual rate since they don't have a market price."""
from __future__ import annotations

from dataclasses import dataclass

from common.data import get_ltp


@dataclass
class Asset:
    name: str
    asset_class: str  # stock, mutual_fund, etf, gold, fd, crypto
    quantity: float
    symbol: str | None = None       # for anything with a live quote (stocks/ETFs/gold ETF/crypto)
    fixed_value: float | None = None  # for FDs / manually valued assets


def asset_value(asset: Asset) -> float:
    if asset.symbol:
        return asset.quantity * get_ltp(asset.symbol)
    if asset.fixed_value is not None:
        return asset.fixed_value
    raise ValueError(f"{asset.name}: must have either a symbol or a fixed_value")


def net_worth_breakdown(assets: list[Asset]) -> dict:
    by_class: dict[str, float] = {}
    total = 0.0
    for a in assets:
        value = asset_value(a)
        by_class[a.asset_class] = by_class.get(a.asset_class, 0.0) + value
        total += value

    allocation_pct = {cls: round(100 * v / total, 1) for cls, v in by_class.items()} if total else {}
    return {
        "total_net_worth": round(total, 2),
        "by_asset_class": {k: round(v, 2) for k, v in by_class.items()},
        "allocation_pct": allocation_pct,
    }
