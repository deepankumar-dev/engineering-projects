"""Classic fast/slow SMA crossover: long when fast SMA > slow SMA, flat otherwise."""
from __future__ import annotations

import pandas as pd

from engine.strategy import Strategy


class SmaCrossover(Strategy):
    def __init__(self, fast: int = 20, slow: int = 50):
        if fast >= slow:
            raise ValueError("fast window must be smaller than slow window")
        self.fast = fast
        self.slow = slow

    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        fast_sma = df["close"].rolling(self.fast).mean()
        slow_sma = df["close"].rolling(self.slow).mean()
        signal = (fast_sma > slow_sma).astype(int)
        return signal
