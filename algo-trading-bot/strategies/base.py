"""Live strategy interface: given price history so far, return a target signal.

Signal convention: 1 = fully long, 0 = flat, -1 = fully short (short only
honored if the broker/account supports it; paper broker here is long-only).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class LiveStrategy(ABC):
    @abstractmethod
    def on_bar(self, history: pd.DataFrame) -> int:
        ...
