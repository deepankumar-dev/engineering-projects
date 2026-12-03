"""Single shared OHLCV data source used by backtesting, the live engine, and the scanner.
Consolidating this in one place means a data-source change (e.g. swapping yfinance
for a broker feed) only has to happen once."""
from __future__ import annotations

import pandas as pd
import yfinance as yf


def load_ohlcv(symbol: str, start: str | None = None, end: str | None = None,
                period: str | None = None, interval: str = "1d") -> pd.DataFrame:
    """Download OHLCV data for a symbol via yfinance.

    Pass either (start[, end]) for a date range, or period (e.g. "1y", "200d")
    for a trailing window. Returns a DataFrame indexed by date with columns:
    open, high, low, close, volume.
    """
    kwargs = {"interval": interval, "progress": False, "auto_adjust": True}
    if period:
        df = yf.download(symbol, period=period, **kwargs)
    else:
        df = yf.download(symbol, start=start, end=end, **kwargs)
    if df.empty:
        raise ValueError(f"No data returned for {symbol}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    return df[["open", "high", "low", "close", "volume"]]


def load_csv(path: str) -> pd.DataFrame:
    """Load OHLCV data from a CSV with a 'date' column and open/high/low/close/volume columns."""
    df = pd.read_csv(path, parse_dates=["date"], index_col="date")
    df.columns = [c.lower() for c in df.columns]
    return df[["open", "high", "low", "close", "volume"]]


def get_ltp(symbol: str) -> float:
    """Last traded (most recent close) price — used by the paper broker and live engine."""
    return float(load_ohlcv(symbol, period="5d")["close"].iloc[-1])
