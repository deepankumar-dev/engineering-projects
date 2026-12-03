"""#13 Market regime classifier: labels each bar as trending, ranging or
volatile. Implemented as an interpretable rule engine over ADX + rolling
realized volatility rather than a black-box ML model — same output contract
(one label per bar), and it's a drop-in place to swap in a trained classifier
(e.g. a small sklearn model over these same features) later.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    up_move, down_move = high.diff(), -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr = pd.concat([high - low, (high - close.shift(1)).abs(), (low - close.shift(1)).abs()], axis=1).max(axis=1)
    atr = tr.rolling(n).mean()
    plus_di = 100 * pd.Series(plus_dm, index=df.index).rolling(n).mean() / atr
    minus_di = 100 * pd.Series(minus_dm, index=df.index).rolling(n).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return dx.rolling(n).mean()


def classify_regime(df: pd.DataFrame, adx_n: int = 14, vol_n: int = 20,
                     trend_threshold: float = 25.0, vol_percentile: float = 0.75) -> pd.Series:
    adx = _adx(df, adx_n)
    returns = df["close"].pct_change()
    realized_vol = returns.rolling(vol_n).std()
    vol_cutoff = realized_vol.quantile(vol_percentile)

    def label(a, v):
        if pd.isna(a) or pd.isna(v):
            return None
        if v >= vol_cutoff:
            return "volatile"
        return "trending" if a >= trend_threshold else "ranging"

    return pd.Series([label(a, v) for a, v in zip(adx, realized_vol)], index=df.index, name="regime")
