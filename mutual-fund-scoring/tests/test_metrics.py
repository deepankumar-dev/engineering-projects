"""
Tests for metrics/risk.py and metrics/returns.py.

The Sharpe ratio test is the important one per the project brief: it
independently re-derives the standard Sharpe formula from its textbook
definition (not by calling helper functions from metrics/risk.py) and
checks our implementation matches that reference value - not just that the
function runs without error.
"""

import numpy as np
import pandas as pd
import pytest

from metrics.returns import annualized_return
from metrics.risk import rolling_1yr_return_series, rolling_1yr_return_std, sharpe_ratio_from_returns


def test_sharpe_ratio_matches_known_reference_calculation():
    returns = pd.Series([0.02, 0.01, -0.01, 0.03, 0.00, -0.02, 0.015, 0.005, -0.005, 0.01])
    risk_free_annual = 0.06
    periods_per_year = 252

    # Independent reference computation (textbook Sharpe formula), not
    # calling any function from metrics/risk.py.
    daily_risk_free = (1 + risk_free_annual) ** (1 / periods_per_year) - 1
    excess = returns.to_numpy() - daily_risk_free
    expected_sharpe = (excess.mean() / excess.std(ddof=1)) * np.sqrt(periods_per_year)

    actual_sharpe = sharpe_ratio_from_returns(returns, risk_free_annual, periods_per_year=periods_per_year)

    assert actual_sharpe == pytest.approx(expected_sharpe, rel=1e-9)


def test_sharpe_ratio_zero_volatility_raises():
    constant_returns = pd.Series([0.001] * 10)
    with pytest.raises(ValueError):
        sharpe_ratio_from_returns(constant_returns, risk_free_annual=0.06)


def test_sharpe_ratio_requires_at_least_two_observations():
    with pytest.raises(ValueError):
        sharpe_ratio_from_returns(pd.Series([0.01]), risk_free_annual=0.06)


def test_annualized_return_matches_known_cagr():
    # NAV that grows by an exact 2x multiple over exactly 2 calendar years.
    # `end_date` is built via DateOffset (not a fixed day count) so that
    # `end_date - DateOffset(years=2)` recovers `start_date` exactly,
    # matching how annualized_return() looks up its window - CAGR is then
    # computed independently using the same actual-days/365.25 convention
    # the implementation uses.
    start_date = pd.Timestamp("2020-01-01")
    end_date = start_date + pd.DateOffset(years=2)
    dates = pd.date_range(start_date, end_date, freq="D")

    start_nav, end_nav = 100.0, 200.0
    growth = np.linspace(0, 1, len(dates))  # linear interpolation in log-space below
    log_navs = np.log(start_nav) + growth * (np.log(end_nav) - np.log(start_nav))
    navs = np.exp(log_navs)

    nav_df = pd.DataFrame({"date": dates, "nav": navs})

    actual_years = (end_date - start_date).days / 365.25
    expected_cagr = (end_nav / start_nav) ** (1 / actual_years) - 1

    result = annualized_return(nav_df, years=2)
    assert result == pytest.approx(expected_cagr, rel=1e-6)


def test_annualized_return_none_when_insufficient_history():
    dates = pd.date_range("2024-01-01", periods=100, freq="D")
    nav_df = pd.DataFrame({"date": dates, "nav": np.linspace(100, 110, 100)})

    assert annualized_return(nav_df, years=5) is None


def test_rolling_1yr_return_std_requires_enough_history():
    dates = pd.date_range("2024-01-01", periods=50, freq="D")
    nav_df = pd.DataFrame({"date": dates, "nav": np.linspace(100, 110, 50)})

    assert rolling_1yr_return_std(nav_df) is None


def test_rolling_1yr_return_series_is_nan_before_window_fills():
    dates = pd.date_range("2020-01-01", periods=500, freq="D")
    nav_df = pd.DataFrame({"date": dates, "nav": np.linspace(100, 150, 500)})

    series = rolling_1yr_return_series(nav_df, window_days=252)
    assert series.iloc[:252].isna().all()
    assert series.iloc[252:].notna().all()
