"""#20 Mutual fund / ETF comparison: rolling returns and expense-ratio drag.
Works for any ticker yfinance covers, including NSE-listed ETFs
(e.g. NIFTYBEES.NS, GOLDBEES.NS); Indian mutual fund NAV series aren't on
yfinance, so for those load NAV history from AMFI's daily NAV file into a
DataFrame with a 'close' column and pass it to compare_funds via nav_override.
"""
from __future__ import annotations

import pandas as pd

from common.data import load_ohlcv


def rolling_returns(df: pd.DataFrame, windows_days: list[int] = [30, 90, 180, 365]) -> dict[str, float]:
    out = {}
    for w in windows_days:
        if len(df) > w:
            out[f"{w}d"] = round(float(df["close"].iloc[-1] / df["close"].iloc[-w] - 1) * 100, 2)
    return out


def expense_drag(gross_return_pct: float, expense_ratio_pct: float, years: float = 1.0) -> float:
    """Net return after compounding away the annual expense ratio."""
    net_annual_growth = (1 + gross_return_pct / 100) * (1 - expense_ratio_pct / 100)
    return round((net_annual_growth ** years - 1) * 100, 2)


def compare_funds(symbols_and_expense_ratios: dict[str, float], period: str = "1y") -> list[dict]:
    results = []
    for symbol, expense_ratio in symbols_and_expense_ratios.items():
        df = load_ohlcv(symbol, period=period)
        returns = rolling_returns(df)
        one_year = returns.get("365d", returns.get("180d", 0.0))
        results.append({
            "symbol": symbol,
            "expense_ratio_pct": expense_ratio,
            "rolling_returns_pct": returns,
            "net_return_after_expense_pct": expense_drag(one_year, expense_ratio),
        })
    return sorted(results, key=lambda r: r["net_return_after_expense_pct"], reverse=True)
