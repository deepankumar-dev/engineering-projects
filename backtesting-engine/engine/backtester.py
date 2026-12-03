"""Core backtest loop: turns signals into positions, fills, and an equity curve."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from engine.metrics import summarize
from engine.strategy import Strategy


@dataclass
class BacktestResult:
    equity_curve: pd.Series
    returns: pd.Series
    positions: pd.Series
    trades: pd.DataFrame
    metrics: dict = field(default_factory=dict)


class Backtester:
    def __init__(
        self,
        initial_capital: float = 100_000.0,
        commission_bps: float = 5.0,
        slippage_bps: float = 5.0,
        periods_per_year: int = 252,
    ):
        self.initial_capital = initial_capital
        self.commission_bps = commission_bps
        self.slippage_bps = slippage_bps
        self.periods_per_year = periods_per_year

    def run(self, df: pd.DataFrame, strategy: Strategy) -> BacktestResult:
        signals = strategy.generate_signals(df).reindex(df.index).fillna(0).clip(-1, 1)
        positions = signals.shift(1).fillna(0)  # trade on next bar's open, no lookahead

        price_returns = df["close"].pct_change().fillna(0)
        strategy_returns = positions * price_returns

        turnover = positions.diff().abs().fillna(positions.abs())
        cost_rate = (self.commission_bps + self.slippage_bps) / 10_000
        costs = turnover * cost_rate
        net_returns = strategy_returns - costs

        equity = self.initial_capital * (1 + net_returns).cumprod()

        trade_points = turnover[turnover > 0]
        trades = pd.DataFrame({
            "date": trade_points.index,
            "position_change": positions.diff().reindex(trade_points.index),
            "price": df["close"].reindex(trade_points.index),
        }).reset_index(drop=True)

        metrics = summarize(equity, net_returns, self.periods_per_year)

        return BacktestResult(
            equity_curve=equity,
            returns=net_returns,
            positions=positions,
            trades=trades,
            metrics=metrics,
        )
