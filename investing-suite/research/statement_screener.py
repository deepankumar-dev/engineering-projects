"""#28 Financial statement screener: custom filters across ROE, debt, growth
and margins, pulling fundamentals via yfinance (free, no key)."""
from __future__ import annotations

from dataclasses import dataclass

import yfinance as yf


@dataclass
class CompanyFundamentals:
    symbol: str
    roe_pct: float | None
    debt_to_equity: float | None
    revenue_growth_pct: float | None
    profit_margin_pct: float | None


def fetch_fundamentals(symbol: str) -> CompanyFundamentals:
    info = yf.Ticker(symbol).info
    return CompanyFundamentals(
        symbol=symbol,
        roe_pct=_pct(info.get("returnOnEquity")),
        debt_to_equity=info.get("debtToEquity"),
        revenue_growth_pct=_pct(info.get("revenueGrowth")),
        profit_margin_pct=_pct(info.get("profitMargins")),
    )


def _pct(value) -> float | None:
    return round(value * 100, 2) if value is not None else None


def screen(symbols: list[str], min_roe_pct: float | None = None, max_debt_to_equity: float | None = None,
           min_revenue_growth_pct: float | None = None, min_profit_margin_pct: float | None = None) -> list[CompanyFundamentals]:
    results = []
    for symbol in symbols:
        try:
            f = fetch_fundamentals(symbol)
        except Exception:
            continue
        if min_roe_pct is not None and (f.roe_pct is None or f.roe_pct < min_roe_pct):
            continue
        if max_debt_to_equity is not None and (f.debt_to_equity is None or f.debt_to_equity > max_debt_to_equity):
            continue
        if min_revenue_growth_pct is not None and (f.revenue_growth_pct is None or f.revenue_growth_pct < min_revenue_growth_pct):
            continue
        if min_profit_margin_pct is not None and (f.profit_margin_pct is None or f.profit_margin_pct < min_profit_margin_pct):
            continue
        results.append(f)
    return results
