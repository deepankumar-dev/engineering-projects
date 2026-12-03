"""#7 Real-time market dashboard: heatmap and sector rotation data.

True WebSocket tick streaming needs a broker's live feed (Kite Ticker, Upstox
WebSocket) — those adapters already exist in trading-suite/live/broker/. This
module supplies the heatmap/sector-rotation computations that would sit on
top of that feed; it works today on polled data and drops straight onto a
tick stream once one is wired in (same output shape either way).
"""
from __future__ import annotations

import pandas as pd

from common.data import load_ohlcv


def compute_heatmap(symbols: list[str]) -> list[dict]:
    rows = []
    for symbol in symbols:
        try:
            df = load_ohlcv(symbol, period="5d")
            change_pct = (df["close"].iloc[-1] / df["close"].iloc[-2] - 1) * 100
            rows.append({"symbol": symbol, "change_pct": round(float(change_pct), 2)})
        except Exception:
            continue
    return sorted(rows, key=lambda r: r["change_pct"], reverse=True)


def sector_rotation(sector_map: dict[str, list[str]], period: str = "1mo") -> list[dict]:
    """sector_map: {"IT": ["TCS.NS", "INFY.NS"], "Banking": ["HDFCBANK.NS", ...]}"""
    results = []
    for sector, symbols in sector_map.items():
        returns = []
        for symbol in symbols:
            try:
                df = load_ohlcv(symbol, period=period)
                returns.append(float(df["close"].iloc[-1] / df["close"].iloc[0] - 1) * 100)
            except Exception:
                continue
        if returns:
            results.append({"sector": sector, "avg_return_pct": round(sum(returns) / len(returns), 2),
                             "symbols_counted": len(returns)})
    return sorted(results, key=lambda r: r["avg_return_pct"], reverse=True)
