import pandas as pd
import pytest

from broker.paper import PaperBroker
from core.engine import TradingEngine
from core.order import OrderStatus
from core.portfolio import Portfolio
from core.risk import RiskLimits, RiskManager
from strategies.base import LiveStrategy


class ScriptedStrategy(LiveStrategy):
    def __init__(self, signals):
        self.signals = iter(signals)

    def on_bar(self, history):
        return next(self.signals)


def make_engine(signals, price=100.0, order_qty=1, limits=None):
    broker = PaperBroker(price_fetcher=lambda s: price, initial_cash=100_000)
    portfolio = Portfolio(starting_cash=100_000)
    risk = RiskManager(limits or RiskLimits())
    strategy = ScriptedStrategy(signals)
    engine = TradingEngine("TCS", strategy, broker, portfolio, risk, order_quantity=order_qty)
    return engine, broker, portfolio


def test_flat_to_long_buys():
    engine, broker, portfolio = make_engine([1])
    order = engine.on_bar(pd.DataFrame())
    assert order.status == OrderStatus.FILLED
    assert portfolio.net_position("TCS") == 1


def test_no_signal_change_places_no_order():
    engine, broker, portfolio = make_engine([1, 1], order_qty=1)
    engine.on_bar(pd.DataFrame())
    order = engine.on_bar(pd.DataFrame())
    assert order is None


def test_long_to_flat_sells():
    engine, broker, portfolio = make_engine([1, 0])
    engine.on_bar(pd.DataFrame())
    order = engine.on_bar(pd.DataFrame())
    assert order.status == OrderStatus.FILLED
    assert portfolio.net_position("TCS") == 0


def test_risk_manager_blocks_oversized_order():
    limits = RiskLimits(max_position_qty=5)
    engine, broker, portfolio = make_engine([1], order_qty=10, limits=limits)
    order = engine.on_bar(pd.DataFrame())
    assert order.status == OrderStatus.REJECTED
    assert portfolio.net_position("TCS") == 0
