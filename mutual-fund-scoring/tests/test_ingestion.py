"""
Tests for data_ingestion/fetch.py's validation logic.

Added after a real run against live AMFI/mfapi data turned up a scheme
with a literal NAV=0.0 on one date (a data error, not a real NAV) that
silently corrupted downstream Sharpe/consistency metrics via -100% then
+inf in the pct_change series - this test locks in the fix.
"""

import pandas as pd

from data_ingestion.fetch import validate_nav_history


def _nav_df(navs: list, start: str = "2024-01-01") -> pd.DataFrame:
    dates = pd.date_range(start, periods=len(navs), freq="B")
    return pd.DataFrame({"date": dates, "nav": navs})


def test_validate_flags_nonpositive_nav():
    navs = [100.0, 101.0, 0.0, 102.0, 103.0]
    df = _nav_df(navs)

    report = validate_nav_history(df, scheme_code=1, display_name="Test Fund")

    assert report.n_nonpositive_nav == 1
    assert not report.passed
    assert any("non-positive" in issue for issue in report.issues)


def test_validate_passes_clean_series():
    navs = [100.0 + i * 0.1 for i in range(300)]
    df = _nav_df(navs)

    report = validate_nav_history(df, scheme_code=2, display_name="Clean Fund")

    assert report.n_nonpositive_nav == 0
    assert report.passed


def test_validate_flags_nan_navs():
    navs = [100.0, 101.0, float("nan"), 102.0]
    df = _nav_df(navs)

    report = validate_nav_history(df, scheme_code=3, display_name="NaN Fund")

    assert report.n_nan_values == 1
    assert not report.passed
