"""#14 Earnings-reaction predictor: given a symbol's past earnings dates,
computes the historical distribution of next-day price reactions to predict
the likely magnitude (not direction — that's not statistically predictable
from price history alone) of the next reaction.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import date

import pandas as pd

from common.data import load_ohlcv


@dataclass
class ReactionStats:
    n_events: int
    avg_move_pct: float
    median_move_pct: float
    std_dev_pct: float
    up_rate_pct: float
    max_move_pct: float


def historical_reactions(symbol: str, earnings_dates: list[date], lookback_period: str = "3y") -> list[float]:
    df = load_ohlcv(symbol, period=lookback_period)
    moves = []
    for d in earnings_dates:
        ts = pd.Timestamp(d)
        after = df[df.index > ts]
        before = df[df.index <= ts]
        if before.empty or after.empty:
            continue
        pre_close = before["close"].iloc[-1]
        post_close = after["close"].iloc[0]
        moves.append((post_close / pre_close - 1) * 100)
    return moves


def predict_reaction(symbol: str, earnings_dates: list[date], lookback_period: str = "3y") -> ReactionStats:
    moves = historical_reactions(symbol, earnings_dates, lookback_period)
    if not moves:
        raise ValueError("No historical earnings reactions found for the given dates")
    up_moves = [m for m in moves if m > 0]
    return ReactionStats(
        n_events=len(moves),
        avg_move_pct=round(sum(moves) / len(moves), 2),
        median_move_pct=round(statistics.median(moves), 2),
        std_dev_pct=round(statistics.pstdev(moves), 2) if len(moves) > 1 else 0.0,
        up_rate_pct=round(100 * len(up_moves) / len(moves), 1),
        max_move_pct=round(max(moves, key=abs), 2),
    )
