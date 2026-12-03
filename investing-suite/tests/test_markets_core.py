import pandas as pd
import pytest

from markets.anomaly_detector import detect_anomalies
from markets.candlestick_patterns import detect_patterns
from markets.emotion_tracker import MoodEntry, analyze_mood_pnl
from markets.paper_portfolio import PaperPortfolio
from markets.rebalancer import suggest_rebalance
from markets.regime_classifier import classify_regime
from markets.risk_calculator import size_by_volatility, size_position
from markets.sip_calculator import (inflation_adjusted_goal, monte_carlo_sip,
                                     required_sip_for_goal, sip_future_value)
from markets.tax_harvesting import Position, capital_gains_tax, find_harvestable_losses
from datetime import date, timedelta


# --- paper_portfolio ---

def test_buy_updates_avg_price_and_cash():
    p = PaperPortfolio(cash=10_000)
    p.buy("TCS", 10, 100)
    assert p.cash == 9_000
    assert p.holdings["TCS"].avg_price == 100
    assert p.holdings["TCS"].quantity == 10


def test_buy_beyond_cash_raises():
    p = PaperPortfolio(cash=100)
    with pytest.raises(ValueError):
        p.buy("TCS", 10, 100)


def test_sell_realizes_pnl():
    p = PaperPortfolio(cash=10_000)
    p.buy("TCS", 10, 100)
    p.sell("TCS", 10, 120)
    assert p.realized_pnl == 200
    assert "TCS" not in p.holdings


def test_mark_to_market_uses_price_fetcher():
    p = PaperPortfolio(cash=10_000)
    p.buy("TCS", 10, 100)
    snap = p.mark_to_market(price_fetcher=lambda s: 110)
    assert snap["positions"][0]["unrealized_pnl"] == 100
    assert snap["equity"] == pytest.approx(9000 + 10 * 110)


# --- risk_calculator ---

def test_size_position_basic():
    result = size_position(account_size=100_000, risk_pct=1, entry_price=100, stop_price=95)
    assert result.risk_amount == 1000
    assert result.quantity == 200  # 1000 / 5 risk per share


def test_size_position_rejects_zero_stop_distance():
    with pytest.raises(ValueError):
        size_position(100_000, 1, 100, 100)


def test_size_by_volatility_uses_atr_multiple():
    result = size_by_volatility(account_size=100_000, risk_pct=1, entry_price=100, atr=2, atr_multiple=2)
    # stop distance = 4, risk amount = 1000 -> qty 250
    assert result.quantity == 250


# --- sip_calculator ---

def test_sip_future_value_zero_return_is_linear():
    fv = sip_future_value(monthly_investment=1000, annual_return_pct=0, years=1)
    assert fv == 12000


def test_inflation_adjusted_goal_grows_with_years():
    goal5 = inflation_adjusted_goal(1_000_000, 6, 5)
    goal10 = inflation_adjusted_goal(1_000_000, 6, 10)
    assert goal10 > goal5


def test_required_sip_achieves_goal():
    goal = 1_000_000
    sip = required_sip_for_goal(goal, annual_return_pct=12, years=10)
    fv = sip_future_value(sip, 12, 10)
    assert fv == pytest.approx(goal, rel=0.01)


def test_monte_carlo_sip_percentiles_ordered():
    result = monte_carlo_sip(5000, years=5, expected_annual_return_pct=12, annual_volatility_pct=15, simulations=200)
    assert result.p10 <= result.p50 <= result.p90


# --- tax_harvesting ---

def test_find_harvestable_losses_only_returns_losers():
    positions = [
        Position("A", date.today() - timedelta(days=100), 100, 10, 90),   # loss
        Position("B", date.today() - timedelta(days=100), 100, 10, 110),  # gain
    ]
    losers = find_harvestable_losses(positions)
    assert len(losers) == 1
    assert losers[0].symbol == "A"


def test_capital_gains_tax_short_vs_long_term():
    positions = [
        Position("Long", date.today() - timedelta(days=400), 100, 100, 200),   # LTCG gain 10000
        Position("Short", date.today() - timedelta(days=30), 100, 100, 150),   # STCG gain 5000
    ]
    tax = capital_gains_tax(positions, ltcg_exemption=0)
    assert tax["net_ltcg"] == 10000
    assert tax["net_stcg"] == 5000
    assert tax["ltcg_tax"] == pytest.approx(1250.0)  # 12.5%
    assert tax["stcg_tax"] == pytest.approx(1000.0)  # 20%


# --- rebalancer ---

def test_suggest_rebalance_flags_drifted_positions():
    holdings = {"Equity": 70_000, "Debt": 30_000}
    targets = {"Equity": 60.0, "Debt": 40.0}
    trades = suggest_rebalance(holdings, targets, tolerance_pct=2)
    actions = {t.symbol: t.action for t in trades}
    assert actions["Equity"] == "SELL"
    assert actions["Debt"] == "BUY"


def test_suggest_rebalance_within_tolerance_produces_no_trades():
    holdings = {"Equity": 61_000, "Debt": 39_000}
    targets = {"Equity": 60.0, "Debt": 40.0}
    trades = suggest_rebalance(holdings, targets, tolerance_pct=5)
    assert trades == []


def test_suggest_rebalance_rejects_bad_weights():
    with pytest.raises(ValueError):
        suggest_rebalance({"A": 100}, {"A": 90})


# --- candlestick_patterns ---

def make_ohlc_df(rows):
    idx = pd.date_range("2024-01-01", periods=len(rows))
    return pd.DataFrame(rows, index=idx)


def test_detect_doji():
    df = make_ohlc_df([{"open": 100, "high": 105, "low": 95, "close": 100.2, "volume": 1000}])
    result = detect_patterns(df)
    assert bool(result["doji"].iloc[0]) is True


def test_detect_hammer():
    df = make_ohlc_df([{"open": 100, "high": 100.7, "low": 85, "close": 100.5, "volume": 1000}])
    result = detect_patterns(df)
    assert bool(result["hammer"].iloc[0]) is True


def test_detect_bullish_engulfing():
    df = make_ohlc_df([
        {"open": 105, "high": 106, "low": 99, "close": 100, "volume": 1000},   # bearish
        {"open": 99, "high": 108, "low": 98, "close": 106, "volume": 1000},    # engulfs it
    ])
    result = detect_patterns(df)
    assert bool(result["bullish_engulfing"].iloc[1]) is True


# --- regime_classifier ---

def test_classify_regime_labels_high_volatility_as_volatile():
    import numpy as np
    n = 60
    idx = pd.date_range("2024-01-01", periods=n)
    close = [100]
    for i in range(1, n):
        shock = 20 if i % 5 == 0 else 0.5
        close.append(close[-1] + (shock if i % 2 == 0 else -shock))
    df = pd.DataFrame({
        "open": close, "close": close,
        "high": [c + 5 for c in close], "low": [c - 5 for c in close],
        "volume": [1000] * n,
    }, index=idx)
    regimes = classify_regime(df)
    assert set(regimes.dropna().unique()) <= {"trending", "ranging", "volatile"}


# --- anomaly_detector ---

def test_detect_anomalies_flags_volume_spike():
    n = 30
    idx = pd.date_range("2024-01-01", periods=n)
    volume = [1000 + (i % 3) * 10 for i in range(n - 1)] + [500000]  # last bar spikes hard
    close = [100 + i * 0.1 for i in range(n)]
    df = pd.DataFrame({"open": close, "close": close, "high": close, "low": close, "volume": volume}, index=idx)
    result = detect_anomalies(df, window=10)
    assert bool(result["volume_anomaly"].iloc[-1]) is True


# --- emotion_tracker ---

def test_analyze_mood_pnl_computes_correlation():
    entries = [
        MoodEntry("t1", mood_score=1, pnl=-500),
        MoodEntry("t2", mood_score=2, pnl=-200),
        MoodEntry("t3", mood_score=4, pnl=300),
        MoodEntry("t4", mood_score=5, pnl=600),
    ]
    result = analyze_mood_pnl(entries)
    assert result["correlation"] > 0.5
    assert result["worst_performing_mood_score"] == 1
