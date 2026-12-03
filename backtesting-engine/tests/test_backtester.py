import numpy as np
import pandas as pd
import pytest

from engine.backtester import Backtester
from engine.metrics import cagr, max_drawdown, sharpe_ratio, total_return
from engine.strategy import Strategy


def make_price_df(prices):
    idx = pd.date_range("2020-01-01", periods=len(prices), freq="D")
    return pd.DataFrame({
        "open": prices, "high": prices, "low": prices, "close": prices,
        "volume": [1_000] * len(prices),
    }, index=idx)


class AlwaysLong(Strategy):
    def generate_signals(self, df):
        return pd.Series(1, index=df.index)


class AlwaysFlat(Strategy):
    def generate_signals(self, df):
        return pd.Series(0, index=df.index)


def test_always_flat_preserves_capital():
    df = make_price_df([100, 105, 95, 110, 90])
    result = Backtester(commission_bps=0, slippage_bps=0).run(df, AlwaysFlat())
    assert result.equity_curve.iloc[-1] == pytest.approx(100_000.0)


def test_always_long_tracks_price_with_one_bar_lag():
    prices = [100, 110, 121]  # +10% each day
    df = make_price_df(prices)
    result = Backtester(commission_bps=0, slippage_bps=0).run(df, AlwaysLong())
    # position is lagged by one bar (no lookahead), so day 0 return is 0
    assert result.returns.iloc[0] == 0
    assert result.returns.iloc[1] == pytest.approx(0.10)
    assert result.returns.iloc[2] == pytest.approx(0.10)


def test_costs_reduce_returns_on_position_changes():
    df = make_price_df([100, 110, 110, 90])
    no_cost = Backtester(commission_bps=0, slippage_bps=0).run(df, AlwaysLong())
    with_cost = Backtester(commission_bps=50, slippage_bps=50).run(df, AlwaysLong())
    assert with_cost.equity_curve.iloc[-1] < no_cost.equity_curve.iloc[-1]


def test_max_drawdown_is_negative_or_zero():
    equity = pd.Series([100, 120, 90, 130, 80])
    dd = max_drawdown(equity)
    # running max hits 130 before the final drop to 80
    assert dd == pytest.approx(80 / 130 - 1.0)
    assert dd <= 0


def test_total_return_and_cagr():
    equity = pd.Series([100] + [100 * 1.01 ** i for i in range(1, 253)])
    assert total_return(equity) == pytest.approx(equity.iloc[-1] / 100 - 1)
    assert cagr(equity, periods_per_year=252) == pytest.approx(1.01 ** 252 - 1, rel=1e-6)


def test_sharpe_ratio_zero_when_no_volatility():
    returns = pd.Series([0.0] * 10)
    assert sharpe_ratio(returns) == 0.0


def test_sharpe_ratio_positive_for_steady_gains():
    returns = pd.Series([0.001, 0.002, 0.0015, 0.0018] * 10)
    assert sharpe_ratio(returns) > 0
