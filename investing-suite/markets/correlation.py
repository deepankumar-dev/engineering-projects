"""#10 Correlation and diversification analyzer for a portfolio."""
from __future__ import annotations

import pandas as pd

from common.data import load_ohlcv


def build_returns_matrix(symbols: list[str], period: str = "1y") -> pd.DataFrame:
    series = {}
    for symbol in symbols:
        df = load_ohlcv(symbol, period=period)
        series[symbol] = df["close"].pct_change().dropna()
    return pd.DataFrame(series).dropna()


def correlation_matrix(symbols: list[str], period: str = "1y") -> pd.DataFrame:
    return build_returns_matrix(symbols, period).corr().round(3)


def diversification_score(symbols: list[str], period: str = "1y") -> dict:
    """Lower average pairwise correlation = better diversified. Score is 1 - avg
    off-diagonal correlation, scaled 0 (fully correlated) to 100 (fully diversified)."""
    corr = correlation_matrix(symbols, period)
    n = len(corr)
    if n < 2:
        return {"score": 100.0, "avg_correlation": 0.0}
    off_diag_sum = corr.values.sum() - n  # subtract the n diagonal 1.0s
    avg_corr = off_diag_sum / (n * (n - 1))
    return {"avg_correlation": round(float(avg_corr), 3), "score": round(float((1 - avg_corr) * 100), 1)}
