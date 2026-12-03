"""
Tests for data_ingestion/clean.py.

Built directly from real cases hit against live AMFI/mfapi data:
  - Axis Banking & PSU Debt Fund's single NAV=0.0 on 2013-04-07 (isolated error)
  - HDFC Liquid Fund's ~100x NAV jump on 2015-08-30 that never reverted
    (structural break, a face-value redenomination)
  - Groww Silver ETF's officially-verified 10:1 split on 2026-02-06
    (known split - history preserved via adjustment, not cut)
  - Tata Silver ETF's real ~30% single-day drop during the January 2026
    silver market crash, which a peer fund (Groww Silver ETF) also showed
    around the same date - the case that motivated peer corroboration and
    the ambiguous bucket, after an earlier, looser reversion tolerance
    mis-classified this exact kind of move as "reverted" and interpolated
    away real market data
"""

import pandas as pd
import pytest

from data_ingestion.clean import apply_known_splits, clean_nav_history


def _nav_df(navs: list, start: str = "2020-01-01") -> pd.DataFrame:
    dates = pd.date_range(start, periods=len(navs), freq="B")
    return pd.DataFrame({"date": dates, "nav": navs})


def test_isolated_zero_nav_is_interpolated_not_dropped():
    # Steady ~100 NAV series with one literal zero in the middle.
    navs = [100.0 + 0.01 * i for i in range(40)]
    navs[20] = 0.0
    df = _nav_df(navs)

    cleaned, report = clean_nav_history(df, scheme_code=1)

    assert len(cleaned) == len(df)  # row preserved, not dropped
    assert cleaned.loc[20, "nav"] > 90  # interpolated back near the trend, not left at 0
    assert report.structural_break_date is None
    assert len(report.interpolated_dates) == 1


def test_isolated_spike_that_reverts_is_interpolated():
    navs = [100.0] * 40
    navs[20] = 250.0  # one-day spike, reverts immediately after
    df = _nav_df(navs)

    cleaned, report = clean_nav_history(df, scheme_code=2)

    assert cleaned.loc[20, "nav"] == pytest.approx(100.0)
    assert report.structural_break_date is None
    # A non-zero spike (unlike a literal <=0 value) shows up as TWO flagged
    # discontinuities - the jump up AND the reversion back down both exceed
    # the threshold - so both neighboring dates legitimately get
    # interpolated (the "recovery" day's value is ~100 either way, so this
    # is harmless, just slightly over-eager reporting).
    assert 1 <= len(report.interpolated_dates) <= 2
    assert (cleaned["nav"].round(0) == 100).all()


def test_structural_break_excludes_prior_data_not_interpolates():
    navs = [100.0] * 20 + [10000.0] * 20  # 100x jump that PERSISTS
    df = _nav_df(navs)

    cleaned, report = clean_nav_history(df, scheme_code=3)

    assert report.structural_break_date is not None
    assert report.interpolated_dates == []  # values weren't altered
    # cleaned data starts at the break - all pre-break rows dropped
    assert (cleaned["nav"] > 5000).all()
    assert len(cleaned) == 20
    assert cleaned["date"].min() == report.clean_from_date


def test_clean_series_is_unchanged():
    navs = [100.0 + 0.05 * i for i in range(50)]
    df = _nav_df(navs)

    cleaned, report = clean_nav_history(df, scheme_code=4)

    pd.testing.assert_frame_equal(cleaned, df)
    assert report.interpolated_dates == []
    assert report.structural_break_date is None


def test_apply_known_splits_adjusts_and_preserves_history():
    navs = [100.0 + 0.1 * i for i in range(20)] + [1004.0 + 0.1 * i for i in range(20)]  # ~10x jump
    df = _nav_df(navs)

    # Row 20 is the first post-split row - use its date as the split date.
    split_date = df.loc[20, "date"]
    known_splits = {5: [{"split_date": str(split_date.date()), "ratio": 10.0, "source": "test"}]}

    adjusted, notes = apply_known_splits(df, scheme_code=5, known_splits=known_splits)

    assert len(adjusted) == len(df)  # no rows dropped
    assert adjusted.loc[0, "nav"] == pytest.approx(df.loc[0, "nav"] / 10.0)
    assert adjusted.loc[19, "nav"] == pytest.approx(df.loc[19, "nav"] / 10.0)
    assert adjusted.loc[20, "nav"] == df.loc[20, "nav"]  # post-split values untouched
    assert notes  # a note explaining the adjustment was recorded


def test_apply_known_splits_is_noop_for_unregistered_scheme():
    df = _nav_df([100.0] * 20)
    adjusted, notes = apply_known_splits(df, scheme_code=999, known_splits={5: [{"split_date": "2020-01-01", "ratio": 10.0}]})

    pd.testing.assert_frame_equal(adjusted, df)
    assert notes == []


def test_peer_corroborated_move_is_left_completely_unmodified():
    # A real, sustained ~30% drop (like the January 2026 silver crash) that
    # a peer fund ALSO shows around the same date - should be recognized
    # as a genuine market event and left untouched, not interpolated.
    navs = [100.0] * 20 + [70.0] * 20  # drops and stays down - does NOT revert
    df = _nav_df(navs)
    peer_navs = [50.0] * 20 + [35.0] * 20  # a different-scale peer, same ~30% drop, same date
    peer_df = _nav_df(peer_navs)

    cleaned, report = clean_nav_history(df, scheme_code=6, peer_dfs=[peer_df])

    assert len(report.corroborated_dates) == 1
    assert report.interpolated_dates == []
    assert report.ambiguous_dates == []
    assert report.structural_break_date is None
    # Values must be completely unchanged - corroboration means "trust the raw data," not "fix it."
    pd.testing.assert_frame_equal(cleaned, df)


def test_uncorroborated_non_reverting_non_persistent_move_is_ambiguous():
    # A ~30% drop with NO peer data, that doesn't cleanly revert (stays
    # down initially) but also doesn't settle at a stable new level (keeps
    # drifting) - this is the case an earlier, looser tolerance would have
    # wrongly called "reverted" and interpolated away.
    navs = [100.0] * 20 + [65.0 - 2 * i for i in range(20)]  # drops ~35%, then keeps drifting down steeply
    df = _nav_df(navs)

    cleaned, report = clean_nav_history(df, scheme_code=7, peer_dfs=None)

    assert len(report.ambiguous_dates) >= 1
    assert report.interpolated_dates == []
    assert report.structural_break_date is None
    # Ambiguous means left alone - the raw drop must still be visible in the output.
    assert cleaned.loc[20, "nav"] == df.loc[20, "nav"]
