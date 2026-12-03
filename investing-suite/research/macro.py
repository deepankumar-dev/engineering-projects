"""#42 Macro dashboard, #43 commodity/input-cost tracker, #44 global market
correlation — grouped together since all three are "pull a handful of
macro/cross-asset tickers and look at how they move together or against
sector performance." Rates/inflation series need FRED (no free ticker); crude,
currency, VIX and cross-market indices are all free via yfinance.
"""
from __future__ import annotations

import pandas as pd

from common.data import load_ohlcv

MACRO_SYMBOLS = {
    "crude_oil": "CL=F",
    "usd_inr": "INR=X",
    "india_vix": "^INDIAVIX",
    "gold": "GC=F",
    "us_10y_yield_proxy": "^TNX",
}

COMMODITY_SYMBOLS = {
    "crude_oil": "CL=F",
    "gold": "GC=F",
    "copper": "HG=F",
    "wheat": "ZW=F",
    "natural_gas": "NG=F",
}

GLOBAL_INDEX_SYMBOLS = {
    "india": "^NSEI",
    "us": "^GSPC",
    "china": "000001.SS",
    "emerging_markets": "EEM",
    "japan": "^N225",
}


def macro_snapshot(period: str = "1mo") -> list[dict]:
    rows = []
    for name, symbol in MACRO_SYMBOLS.items():
        try:
            df = load_ohlcv(symbol, period=period)
            change_pct = (df["close"].iloc[-1] / df["close"].iloc[0] - 1) * 100
            rows.append({"indicator": name, "symbol": symbol, "last": round(float(df["close"].iloc[-1]), 2),
                         "change_pct": round(float(change_pct), 2)})
        except Exception:
            continue
    return rows


def commodity_price_vs_sector(commodity_symbol: str, sector_symbols: list[str], period: str = "1y") -> dict:
    """Correlation between a commodity's price and a sector's stock returns —
    e.g. crude oil vs paint/tyre stocks, or copper vs cable manufacturers."""
    commodity_returns = load_ohlcv(commodity_symbol, period=period)["close"].pct_change().dropna()
    correlations = {}
    for symbol in sector_symbols:
        try:
            stock_returns = load_ohlcv(symbol, period=period)["close"].pct_change().dropna()
            aligned = pd.concat([commodity_returns, stock_returns], axis=1, join="inner").dropna()
            if len(aligned) > 5:
                correlations[symbol] = round(float(aligned.iloc[:, 0].corr(aligned.iloc[:, 1])), 3)
        except Exception:
            continue
    return correlations


def global_index_correlation(period: str = "1y") -> pd.DataFrame:
    returns = {}
    for name, symbol in GLOBAL_INDEX_SYMBOLS.items():
        try:
            returns[name] = load_ohlcv(symbol, period=period)["close"].pct_change().dropna()
        except Exception:
            continue
    return pd.DataFrame(returns).dropna().corr().round(3)
