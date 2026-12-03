"""Setup rules: each takes an indicator-enriched DataFrame and returns True if
the LAST row matches the setup. Add new rules here to grow the scanner."""
from __future__ import annotations

import pandas as pd


def rsi_oversold(df: pd.DataFrame) -> bool:
    return bool(df["rsi_14"].iloc[-1] < 30)


def rsi_overbought(df: pd.DataFrame) -> bool:
    return bool(df["rsi_14"].iloc[-1] > 70)


def macd_bullish_cross(df: pd.DataFrame) -> bool:
    if len(df) < 2:
        return False
    prev, last = df.iloc[-2], df.iloc[-1]
    return bool(prev["macd_line"] < prev["macd_signal"] and last["macd_line"] > last["macd_signal"])


def macd_bearish_cross(df: pd.DataFrame) -> bool:
    if len(df) < 2:
        return False
    prev, last = df.iloc[-2], df.iloc[-1]
    return bool(prev["macd_line"] > prev["macd_signal"] and last["macd_line"] < last["macd_signal"])


def golden_cross(df: pd.DataFrame) -> bool:
    if len(df) < 2:
        return False
    prev, last = df.iloc[-2], df.iloc[-1]
    return bool(prev["sma_20"] < prev["sma_50"] and last["sma_20"] > last["sma_50"])


def bollinger_breakout_up(df: pd.DataFrame) -> bool:
    last = df.iloc[-1]
    return bool(last["close"] > last["bb_upper"])

def bollinger_breakout_down(df: pd.DataFrame) -> bool:
    last = df.iloc[-1]
    return bool(last["close"] < last["bb_lower"])


def strong_trend(df: pd.DataFrame) -> bool:
    return bool(df["adx_14"].iloc[-1] > 25)


def volume_spike(df: pd.DataFrame, multiple: float = 2.0) -> bool:
    last = df.iloc[-1]
    return bool(last["volume"] > multiple * last["volume_sma_20"])


RULES = {
    "rsi_oversold": rsi_oversold,
    "rsi_overbought": rsi_overbought,
    "macd_bullish_cross": macd_bullish_cross,
    "macd_bearish_cross": macd_bearish_cross,
    "golden_cross": golden_cross,
    "bollinger_breakout_up": bollinger_breakout_up,
    "bollinger_breakout_down": bollinger_breakout_down,
    "strong_trend": strong_trend,
    "volume_spike": volume_spike,
}
