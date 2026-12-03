from __future__ import annotations

import pandas as pd

from strategies.base import LiveStrategy


class SmaCrossover(LiveStrategy):
    def __init__(self, fast: int = 20, slow: int = 50):
        if fast >= slow:
            raise ValueError("fast window must be smaller than slow window")
        self.fast = fast
        self.slow = slow

    def on_bar(self, history: pd.DataFrame) -> int:
        if len(history) < self.slow:
            return 0
        fast_sma = history["close"].tail(self.slow).rolling(self.fast).mean().iloc[-1]
        slow_sma = history["close"].tail(self.slow).mean()
        return 1 if fast_sma > slow_sma else 0
