"""Bar feed for paper-mode runs: pulls recent OHLCV history via yfinance on a
poll interval. A real live feed (broker WebSocket ticks) would implement the
same `get_history(symbol) -> DataFrame` contract."""
from __future__ import annotations

import pandas as pd
import yfinance as yf


class YFinancePollingFeed:
    def __init__(self, lookback_days: int = 200, interval: str = "1d"):
        self.lookback_days = lookback_days
        self.interval = interval

    def get_history(self, symbol: str) -> pd.DataFrame:
        df = yf.download(
            symbol, period=f"{self.lookback_days}d", interval=self.interval,
            progress=False, auto_adjust=True,
        )
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [c.lower() for c in df.columns]
        return df[["open", "high", "low", "close", "volume"]]

    def get_ltp(self, symbol: str) -> float:
        return float(self.get_history(symbol)["close"].iloc[-1])
