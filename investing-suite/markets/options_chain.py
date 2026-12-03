"""#4 Options chain analyzer: open interest, max pain, IV, payoff diagrams.

yfinance exposes option chains for US-listed underlyings (NSE/BSE F&O chains
aren't on any free API); this works out of the box for e.g. AAPL, and the same
functions work for NSE symbols the moment you plug in a paid NSE options feed
that returns the same calls/puts DataFrame shape (strike, openInterest, impliedVolatility).
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf


def get_chain(symbol: str, expiry: str | None = None) -> dict[str, pd.DataFrame]:
    ticker = yf.Ticker(symbol)
    expiries = ticker.options
    if not expiries:
        raise ValueError(f"No options data available for {symbol}")
    expiry = expiry or expiries[0]
    chain = ticker.option_chain(expiry)
    return {"calls": chain.calls, "puts": chain.puts, "expiry": expiry}


def max_pain(calls: pd.DataFrame, puts: pd.DataFrame) -> float:
    """Strike price at which option writers' total payout is minimized."""
    strikes = sorted(set(calls["strike"]) | set(puts["strike"]))
    best_strike, min_payout = None, float("inf")
    for s in strikes:
        call_payout = ((s - calls["strike"]).clip(lower=0) * calls["openInterest"]).sum()
        put_payout = ((puts["strike"] - s).clip(lower=0) * puts["openInterest"]).sum()
        total = call_payout + put_payout
        if total < min_payout:
            min_payout, best_strike = total, s
    return best_strike


def payoff_diagram(strike: float, premium: float, option_type: str, position: str,
                    spot_range: tuple[float, float], steps: int = 50) -> list[tuple[float, float]]:
    """P&L at expiry across a range of spot prices for a single option leg."""
    low, high = spot_range
    step = (high - low) / steps
    points = []
    for i in range(steps + 1):
        spot = low + i * step
        if option_type.lower() == "call":
            intrinsic = max(spot - strike, 0)
        else:
            intrinsic = max(strike - spot, 0)
        pnl = (intrinsic - premium) if position.lower() == "long" else (premium - intrinsic)
        points.append((round(spot, 2), round(pnl, 2)))
    return points


def average_iv(calls: pd.DataFrame, puts: pd.DataFrame) -> float:
    all_iv = pd.concat([calls["impliedVolatility"], puts["impliedVolatility"]])
    return round(all_iv.mean() * 100, 2)
