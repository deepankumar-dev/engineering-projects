"""
Data ingestion: pull daily NAV history for a fund scheme code, cache it
locally, and validate it before it's handed to the metrics module.

--------------------------------------------------------------------------
ASSUMPTION FLAGGED FOR YOUR REVIEW: data source is mfapi.in, not AMFI directly
--------------------------------------------------------------------------
AMFI publishes two different things, and neither is a direct fit for "give
me N years of daily NAV history for scheme code X" over a simple HTTP GET:

  - https://www.amfiindia.com/spages/NAVAll.txt - TODAY's NAV for every
    scheme in one large text file. No history, and not scoped to a single
    fund.
  - AMFI's historical NAV report (portal.amfiindia.com) - does have
    history, but is an ASPX form endpoint designed for a browser session
    (form POST, date-range params, session cookies), not a stable
    programmatic API. It's fragile to script against and prone to
    silently breaking on AMFI-side changes.

This module instead uses https://api.mfapi.in/mf/<scheme_code> - a free,
no-key, community-run JSON API that mirrors AMFI's own published NAV
history per scheme code and is widely used for exactly this purpose. It is
a third-party aggregator, not an official AMFI endpoint - if it ever goes
down or starts returning stale data, that's a real dependency risk worth
knowing about. Swapping to a direct AMFI scrape later would only require
changing this file; nothing downstream (metrics/, scoring/, output/) knows
or cares where the NAV series came from.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

from config.settings import CACHE_DIR, CACHE_MAX_AGE_DAYS

logger = logging.getLogger(__name__)

MFAPI_BASE_URL = "https://api.mfapi.in/mf"
# A single day's NAV move bigger than this is treated as a possible
# discontinuity (e.g. a scheme merger, a large one-off distribution, or a
# data error) worth flagging - not a hard error, just a signal to look closer.
# Ordinary mutual fund NAVs (unlike individual stocks) essentially never move
# this much in a single day under normal conditions.
DISCONTINUITY_THRESHOLD = 0.15


@dataclass
class ValidationReport:
    scheme_code: int
    display_name: str
    n_rows: int
    date_min: pd.Timestamp | None
    date_max: pd.Timestamp | None
    n_missing_business_days: int
    n_duplicate_dates: int
    n_nan_values: int
    n_nonpositive_nav: int = 0
    discontinuity_dates: list = field(default_factory=list)
    passed: bool = True
    issues: list = field(default_factory=list)

    def summary(self) -> str:
        status = "OK" if self.passed else "ISSUES FOUND"
        lines = [
            f"[{self.scheme_code}] {self.display_name}: {status}",
            f"  rows={self.n_rows} range={self.date_min} -> {self.date_max}",
            f"  missing_business_days~={self.n_missing_business_days} duplicate_dates={self.n_duplicate_dates} "
            f"nan_values={self.n_nan_values} nonpositive_nav={self.n_nonpositive_nav}",
        ]
        if self.discontinuity_dates:
            lines.append(
                f"  possible discontinuities (>{DISCONTINUITY_THRESHOLD:.0%} single-day NAV move, "
                f"could be a merger/split/data error - not auto-detected as which): "
                f"{[str(d.date()) for d in self.discontinuity_dates]}"
            )
        for issue in self.issues:
            lines.append(f"  - {issue}")
        return "\n".join(lines)


def _cache_path(scheme_code: int) -> Path:
    return CACHE_DIR / f"{scheme_code}.parquet"


def _is_cache_fresh(path: Path) -> bool:
    if not path.exists():
        return False
    age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
    return age < timedelta(days=CACHE_MAX_AGE_DAYS)


def fetch_nav_history(
    scheme_code: int,
    use_cache: bool = True,
    force_refresh: bool = False,
    timeout: int = 20,
) -> pd.DataFrame:
    """
    Fetch full daily NAV history for one AMFI scheme code, using a local
    parquet cache to avoid re-hitting the API every run.

    Returns a DataFrame with columns ["date", "nav"], sorted ascending by
    date (mfapi.in returns newest-first, so this function reverses it -
    every other module in this project assumes ascending order).
    """
    cache_path = _cache_path(scheme_code)

    if use_cache and not force_refresh and _is_cache_fresh(cache_path):
        logger.info("Loading scheme %s from cache (%s)", scheme_code, cache_path)
        return pd.read_parquet(cache_path)

    logger.info("Fetching scheme %s from mfapi.in", scheme_code)
    response = requests.get(f"{MFAPI_BASE_URL}/{scheme_code}", timeout=timeout)
    response.raise_for_status()
    payload = response.json()

    records = payload.get("data", [])
    if not records:
        raise ValueError(
            f"mfapi.in returned no NAV data for scheme code {scheme_code}. The scheme may have been "
            f"merged, renamed, or delisted - AMFI/mfapi does not expose a corporate-action feed this "
            f"module can check automatically, so this needs a manual look "
            f"(https://api.mfapi.in/mf/{scheme_code} in a browser, or search mfapi.in for the new name)."
        )

    df = pd.DataFrame(records)
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df = df.sort_values("date").reset_index(drop=True)
    df = df[["date", "nav"]]

    if use_cache:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(cache_path, index=False)
        logger.info("Cached scheme %s -> %s", scheme_code, cache_path)

    return df


def validate_nav_history(df: pd.DataFrame, scheme_code: int, display_name: str) -> ValidationReport:
    """
    Basic data-quality checks on a NAV history frame:
      - NaNs / duplicate dates
      - gaps in the date index bigger than a business-day calendar would
        explain (coarse check - doesn't know India's specific market
        holiday calendar, just flags gaps that look too large for weekends
        alone)
      - single-day NAV moves above DISCONTINUITY_THRESHOLD, which could
        indicate a merger, a large one-off distribution being reflected in
        NAV, or a data error - flagged for you to look at, not auto-classified
    """
    issues = []

    if df.empty:
        return ValidationReport(
            scheme_code=scheme_code,
            display_name=display_name,
            n_rows=0,
            date_min=None,
            date_max=None,
            n_missing_business_days=0,
            n_duplicate_dates=0,
            n_nan_values=0,
            passed=False,
            issues=["DataFrame is empty"],
        )

    n_nan = int(df["nav"].isna().sum())
    if n_nan > 0:
        issues.append(f"{n_nan} NaN NAV values found")

    # A NAV of 0 (or negative) is never legitimate - unlike a stock price,
    # which can genuinely be small, a fund NAV hitting exactly 0 is a data
    # error (seen in practice in AMFI/mfapi's mirrored history), not a real
    # market event, and it corrupts every downstream metric (pct_change
    # against 0 produces -100% then +inf, which silently turns Sharpe/
    # consistency calculations into NaN or nonsense).
    n_nonpositive = int((df["nav"] <= 0).sum())
    if n_nonpositive > 0:
        bad_dates = df.loc[df["nav"] <= 0, "date"].dt.date.tolist()
        issues.append(f"{n_nonpositive} non-positive NAV value(s) found at {bad_dates} - a data error, not a real NAV")

    n_duplicates = int(df["date"].duplicated().sum())
    if n_duplicates > 0:
        issues.append(f"{n_duplicates} duplicate dates found")

    dates = df["date"]
    n_missing = 0
    if len(dates) > 1:
        expected_business_days = pd.bdate_range(dates.min(), dates.max())
        n_missing = len(expected_business_days) - dates.nunique()
        if len(expected_business_days) > 0 and n_missing / len(expected_business_days) > 0.15:
            issues.append(
                f"~{n_missing} missing business days out of ~{len(expected_business_days)} expected "
                f"(more than weekends/holidays alone would explain)"
            )

    daily_pct_change = df["nav"].pct_change(fill_method=None).abs()
    discontinuity_mask = daily_pct_change > DISCONTINUITY_THRESHOLD
    discontinuity_dates = df.loc[discontinuity_mask, "date"].tolist()
    if discontinuity_dates:
        issues.append(
            f"{len(discontinuity_dates)} single-day NAV move(s) exceeding {DISCONTINUITY_THRESHOLD:.0%} - "
            f"possible merger/split/data error, needs a manual look"
        )

    passed = len(issues) == 0
    return ValidationReport(
        scheme_code=scheme_code,
        display_name=display_name,
        n_rows=len(df),
        date_min=dates.min(),
        date_max=dates.max(),
        n_missing_business_days=max(n_missing, 0),
        n_duplicate_dates=n_duplicates,
        n_nan_values=n_nan,
        n_nonpositive_nav=n_nonpositive,
        discontinuity_dates=discontinuity_dates,
        passed=passed,
        issues=issues,
    )


def fetch_and_validate(
    scheme_code: int,
    display_name: str,
    use_cache: bool = True,
    force_refresh: bool = False,
) -> tuple:
    """Convenience wrapper: fetch, then validate, returning (df, report)."""
    df = fetch_nav_history(scheme_code, use_cache=use_cache, force_refresh=force_refresh)
    report = validate_nav_history(df, scheme_code, display_name)
    return df, report


if __name__ == "__main__":
    # Quick manual smoke test: python -m data_ingestion.fetch
    logging.basicConfig(level=logging.INFO)
    from config.settings import FUND_CATEGORIES

    for category_config in FUND_CATEGORIES.values():
        for fund in category_config.funds:
            data, rep = fetch_and_validate(fund.scheme_code, fund.display_name)
            print(rep.summary())
