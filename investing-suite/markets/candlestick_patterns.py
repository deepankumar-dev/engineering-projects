"""#6 Candlestick pattern detector.

Detects patterns directly from OHLC data rather than running CV on rendered
chart images — same patterns, far more reliable (no rendering/resolution
artifacts), and it's the approach every real trading platform actually uses
under the hood. Swap in a CNN over rendered candles later if you specifically
need image-based detection (e.g. for scanning screenshots you don't have OHLC for).
"""
from __future__ import annotations

import pandas as pd


def _body(row) -> float:
    return abs(row["close"] - row["open"])


def _range(row) -> float:
    return row["high"] - row["low"]


def is_doji(row, threshold: float = 0.1) -> bool:
    rng = _range(row)
    return rng > 0 and _body(row) / rng < threshold


def is_hammer(row) -> bool:
    rng = _range(row)
    if rng == 0:
        return False
    body = _body(row)
    lower_wick = min(row["open"], row["close"]) - row["low"]
    upper_wick = row["high"] - max(row["open"], row["close"])
    return lower_wick > 2 * body and upper_wick < body


def is_shooting_star(row) -> bool:
    rng = _range(row)
    if rng == 0:
        return False
    body = _body(row)
    upper_wick = row["high"] - max(row["open"], row["close"])
    lower_wick = min(row["open"], row["close"]) - row["low"]
    return upper_wick > 2 * body and lower_wick < body


def is_bullish_engulfing(prev, cur) -> bool:
    return (prev["close"] < prev["open"] and cur["close"] > cur["open"]
            and cur["open"] <= prev["close"] and cur["close"] >= prev["open"])


def is_bearish_engulfing(prev, cur) -> bool:
    return (prev["close"] > prev["open"] and cur["close"] < cur["open"]
            and cur["open"] >= prev["close"] and cur["close"] <= prev["open"])


def detect_patterns(df: pd.DataFrame) -> pd.DataFrame:
    """Returns df with one boolean column per pattern, aligned to df.index."""
    out = df.copy()
    out["doji"] = df.apply(is_doji, axis=1)
    out["hammer"] = df.apply(is_hammer, axis=1)
    out["shooting_star"] = df.apply(is_shooting_star, axis=1)
    out["bullish_engulfing"] = [False] + [
        is_bullish_engulfing(df.iloc[i - 1], df.iloc[i]) for i in range(1, len(df))
    ]
    out["bearish_engulfing"] = [False] + [
        is_bearish_engulfing(df.iloc[i - 1], df.iloc[i]) for i in range(1, len(df))
    ]
    return out
