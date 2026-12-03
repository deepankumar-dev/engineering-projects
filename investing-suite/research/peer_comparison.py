"""#30 Peer comparison generator: auto-builds a comps table (P/E, P/B, ROE,
margins) for any list of listed peers via yfinance."""
from __future__ import annotations

import yfinance as yf

from research.statement_screener import fetch_fundamentals


def build_comps_table(symbols: list[str]) -> list[dict]:
    rows = []
    for symbol in symbols:
        try:
            info = yf.Ticker(symbol).info
            fundamentals = fetch_fundamentals(symbol)
            rows.append({
                "symbol": symbol,
                "pe_ratio": info.get("trailingPE"),
                "pb_ratio": info.get("priceToBook"),
                "roe_pct": fundamentals.roe_pct,
                "profit_margin_pct": fundamentals.profit_margin_pct,
                "revenue_growth_pct": fundamentals.revenue_growth_pct,
                "market_cap": info.get("marketCap"),
            })
        except Exception:
            continue
    return rows


def rank_by_valuation(comps: list[dict], metric: str = "pe_ratio", ascending: bool = True) -> list[dict]:
    valid = [c for c in comps if c.get(metric) is not None]
    return sorted(valid, key=lambda c: c[metric], reverse=not ascending)
