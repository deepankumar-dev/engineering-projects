"""Price data loading for the backtester."""
from __future__ import annotations

import pandas as pd
import yfinance as yf


def load_ohlcv(symbol: str, start: str, end: str | None = None, interval: str = "1d") -> pd.DataFrame:
    """Download OHLCV data for a symbol via yfinance.

    Returns a DataFrame indexed by date with columns:
    open, high, low, close, volume
    """
    df = yf.download(symbol, start=start, end=end, interval=interval, progress=False, auto_adjust=True)
    if df.empty:
        raise ValueError(f"No data returned for {symbol} between {start} and {end}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    return df[["open", "high", "low", "close", "volume"]]


def load_csv(path: str) -> pd.DataFrame:
    """Load OHLCV data from a CSV with a 'date' column and open/high/low/close/volume columns."""
    df = pd.read_csv(path, parse_dates=["date"], index_col="date")
    df.columns = [c.lower() for c in df.columns]
    return df[["open", "high", "low", "close", "volume"]]
