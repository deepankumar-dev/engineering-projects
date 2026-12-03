import numpy as np
import pandas as pd
import pytest

import indicators as ind


def make_df(closes, highs=None, lows=None, volumes=None):
    n = len(closes)
    idx = pd.date_range("2020-01-01", periods=n, freq="D")
    return pd.DataFrame({
        "open": closes,
        "high": highs or [c + 1 for c in closes],
        "low": lows or [c - 1 for c in closes],
        "close": closes,
        "volume": volumes or [1000] * n,
    }, index=idx)


def test_sma_matches_manual_average():
    df = make_df([1, 2, 3, 4, 5])
    result = ind.sma(df, 3)
    assert result.iloc[-1] == pytest.approx((3 + 4 + 5) / 3)
    assert pd.isna(result.iloc[0])


def test_ema_converges_toward_trend():
    df = make_df(list(range(1, 51)))
    e = ind.ema(df, 10)
    assert e.iloc[-1] > e.iloc[10]  # trending up, EMA should rise


def test_rsi_is_100_for_pure_uptrend():
    df = make_df(list(range(1, 30)))
    r = ind.rsi(df, 14)
    assert r.iloc[-1] == pytest.approx(100.0)


def test_rsi_is_0_for_pure_downtrend():
    df = make_df(list(range(30, 1, -1)))
    r = ind.rsi(df, 14)
    assert r.iloc[-1] == pytest.approx(0.0)


def test_macd_hist_is_line_minus_signal():
    df = make_df([100 + i + (i % 5) for i in range(60)])
    result = ind.macd(df)
    hist = result["macd_line"] - result["macd_signal"]
    pd.testing.assert_series_equal(result["macd_hist"], hist, check_names=False)


def test_bollinger_upper_above_lower():
    df = make_df([100 + np.sin(i) * 5 for i in range(40)])
    bands = ind.bollinger_bands(df)
    valid = bands["bb_upper"].dropna()
    assert (valid >= bands["bb_lower"].dropna()).all()


def test_atr_nonnegative():
    df = make_df([100, 102, 98, 105, 95, 110, 90], highs=[102, 104, 100, 107, 97, 112, 92], lows=[98, 100, 96, 103, 93, 108, 88])
    a = ind.atr(df, 3)
    assert (a.dropna() >= 0).all()


def test_stochastic_bounded_0_100():
    df = make_df([100 + np.sin(i) * 10 for i in range(40)])
    s = ind.stochastic(df)
    k = s["stoch_k"].dropna()
    assert (k >= -0.01).all() and (k <= 100.01).all()


def test_obv_increases_on_up_days():
    df = make_df([100, 105, 103], volumes=[1000, 2000, 1500])
    o = ind.obv(df)
    assert o.iloc[1] == 1000 + 2000
    assert o.iloc[2] == 1000 + 2000 - 1500


def test_williams_r_bounded():
    df = make_df([100 + np.sin(i) * 10 for i in range(40)])
    w = ind.williams_r(df, 14).dropna()
    assert (w >= -100.01).all() and (w <= 0.01).all()


def test_roc_matches_pct_change():
    df = make_df([100, 110, 121])
    r = ind.roc(df, 1)
    assert r.iloc[1] == pytest.approx(10.0)
    assert r.iloc[2] == pytest.approx(10.0)


def test_compute_all_produces_20_plus_indicator_columns():
    df = make_df([100 + i + np.sin(i) * 5 for i in range(80)], volumes=[1000 + i * 10 for i in range(80)])
    out = ind.compute_all(df)
    indicator_cols = [c for c in out.columns if c not in df.columns]
    assert len(indicator_cols) >= 20
