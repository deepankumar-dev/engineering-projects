"""
Risk / consistency metrics: Sharpe ratio and rolling 1-year return
standard deviation.

Sharpe ratio calculation is split into two functions - `sharpe_ratio`
(takes a NAV DataFrame, the convenient entry point) and
`sharpe_ratio_from_returns` (takes a raw returns array, the standard
textbook formula) - specifically so tests/test_metrics.py can verify the
core formula against an independently-computed reference value without
also depending on NAV-to-returns conversion being correct.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from config.settings import TRADING_DAYS_PER_YEAR
from metrics.returns import daily_returns


def sharpe_ratio_from_returns(
    returns: pd.Series,
    risk_free_annual: float,
    periods_per_year: int = TRADING_DAYS_PER_YEAR,
) -> float:
    """
    Annualized Sharpe ratio: mean daily excess return over the daily
    risk-free rate, divided by the standard deviation of daily returns,
    annualized by sqrt(periods_per_year).

    The risk-free rate is converted from an annual to a daily rate via
    geometric compounding - `(1 + annual) ** (1/periods_per_year) - 1` -
    rather than a naive `annual / periods_per_year`, since that's the
    standard, small-but-correct way to de-annualize a rate.

    `returns` should have no leading NaN (e.g. from `.pct_change()`'s
    first row) - drop it before calling this, or pandas' `.std()`/`.mean()`
    will silently skip NaNs anyway (they do, by default), which is fine
    for a single leading NaN but worth knowing.
    """
    returns = returns.dropna()
    if len(returns) < 2:
        raise ValueError("Need at least 2 return observations to compute a standard deviation")

    daily_risk_free = (1 + risk_free_annual) ** (1 / periods_per_year) - 1
    excess_returns = returns - daily_risk_free

    std = excess_returns.std()  # pandas default ddof=1 (sample std)
    if std == 0:
        raise ValueError("Zero return volatility - Sharpe ratio is undefined (division by zero)")

    return (excess_returns.mean() / std) * np.sqrt(periods_per_year)


def sharpe_ratio(nav_df: pd.DataFrame, risk_free_annual: float) -> float | None:
    """Sharpe ratio computed directly from a NAV DataFrame. None if there isn't enough history."""
    returns = daily_returns(nav_df).dropna()
    if len(returns) < 2:
        return None
    try:
        return sharpe_ratio_from_returns(returns, risk_free_annual)
    except ValueError:
        return None


def annualized_volatility(nav_df: pd.DataFrame, periods_per_year: int = TRADING_DAYS_PER_YEAR) -> float | None:
    """
    Standard deviation of daily returns, annualized by sqrt(periods_per_year)
    - the same denominator Sharpe ratio divides by, exposed here directly
    because it's used as a gating signal in scoring/score.py: a fund whose
    own volatility is near zero (e.g. a liquid/overnight fund) makes Sharpe
    numerically unstable (dividing by a near-zero number), regardless of
    what the resulting ratio happens to look like. See scoring/score.py's
    SHARPE_MIN_VOLATILITY for how this is used.
    """
    returns = daily_returns(nav_df).dropna()
    if len(returns) < 2:
        return None
    return returns.std() * np.sqrt(periods_per_year)


def rolling_1yr_return_series(nav_df: pd.DataFrame, window_days: int = TRADING_DAYS_PER_YEAR) -> pd.Series:
    """
    Trailing `window_days`-trading-day return computed at every point in
    the series: `nav[t] / nav[t - window_days] - 1`. This is a *series* of
    overlapping 1-year returns, one per trading day (once enough history
    exists) - NOT a single annualized return. Its standard deviation
    (`rolling_1yr_return_std` below) answers a different question than
    Sharpe's daily-volatility measure: "how much did the fund's 1-year
    return vary depending on which day you happened to invest?" - a direct
    consistency measure relevant to someone timing a lump-sum or SIP entry.
    """
    return nav_df["nav"] / nav_df["nav"].shift(window_days) - 1


def rolling_1yr_return_std(nav_df: pd.DataFrame, window_days: int = TRADING_DAYS_PER_YEAR) -> float | None:
    """Standard deviation of the rolling 1-year return series. None if there isn't enough history."""
    series = rolling_1yr_return_series(nav_df, window_days=window_days).dropna()
    if len(series) < 2:
        return None
    return series.std()
