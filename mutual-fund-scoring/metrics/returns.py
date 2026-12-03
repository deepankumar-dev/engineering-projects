"""
Return metrics: annualized (CAGR) returns over standard lookback windows.

These are standard, well-defined formulas (unlike scoring/, which is
intentionally left for you to design) - implemented here so every fund's
1/3/5-year return numbers are computed identically and are independently
testable.
"""

from __future__ import annotations

import pandas as pd


def annualized_return(nav_df: pd.DataFrame, years: int) -> float | None:
    """
    CAGR over the trailing `years` years, computed from the NAV closest to
    (but not after) `years` years before the most recent available date.

    Returns None if the fund doesn't have `years` years of history yet -
    silently computing a "3-year return" from 18 months of data would be
    misleading, not a reasonable approximation.

    `nav_df` must have columns ["date", "nav"], sorted ascending by date
    (exactly what data_ingestion.fetch.fetch_nav_history returns).
    """
    if nav_df.empty:
        return None

    end_date = nav_df["date"].iloc[-1]
    end_nav = nav_df["nav"].iloc[-1]

    target_start_date = end_date - pd.DateOffset(years=years)
    if nav_df["date"].iloc[0] > target_start_date:
        return None  # not enough history

    # Closest available trading day at or before the target start date -
    # NAVs aren't published on non-business days, so an exact date match
    # usually won't exist.
    eligible = nav_df[nav_df["date"] <= target_start_date]
    start_row = eligible.iloc[-1]
    start_date, start_nav = start_row["date"], start_row["nav"]

    actual_years = (end_date - start_date).days / 365.25
    if actual_years <= 0 or start_nav <= 0:
        return None

    return (end_nav / start_nav) ** (1 / actual_years) - 1


def compute_annualized_returns(nav_df: pd.DataFrame, periods_years: list) -> dict:
    """Convenience wrapper: {years: annualized_return_or_None} for each period."""
    return {years: annualized_return(nav_df, years) for years in periods_years}


def daily_returns(nav_df: pd.DataFrame) -> pd.Series:
    """Day-over-day percentage change in NAV, indexed like `nav_df`."""
    return nav_df["nav"].pct_change(fill_method=None)
