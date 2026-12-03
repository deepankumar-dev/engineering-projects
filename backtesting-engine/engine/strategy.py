"""Strategy base class. Subclass and implement generate_signals()."""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class Strategy(ABC):
    """A strategy consumes OHLCV data and outputs a position signal per bar.

    Signal convention: 1 = fully long, 0 = flat, -1 = fully short.
    generate_signals must return a Series aligned to df.index.
    """

    @abstractmethod
    def generate_signals(self, df: pd.DataFrame) -> pd.Series:
        ...
