import pytest

from broker.paper import PaperBroker
from core.order import Order, OrderSide, OrderStatus


def fixed_price(price):
    return lambda symbol: price


def test_buy_fills_and_debits_cash():
    broker = PaperBroker(price_fetcher=fixed_price(100.0), initial_cash=10_000, commission_bps=0, slippage_bps=0)
    order = Order(symbol="TCS", side=OrderSide.BUY, quantity=10)
    filled = broker.place_order(order)

    assert filled.status == OrderStatus.FILLED
    assert filled.filled_price == pytest.approx(100.0)
    assert broker.get_cash() == pytest.approx(9_000.0)
    assert broker.get_positions()["TCS"] == 10


def test_sell_without_position_is_rejected():
    broker = PaperBroker(price_fetcher=fixed_price(100.0), initial_cash=10_000)
    order = Order(symbol="TCS", side=OrderSide.SELL, quantity=5)
    filled = broker.place_order(order)

    assert filled.status == OrderStatus.REJECTED
    assert broker.get_cash() == pytest.approx(10_000.0)


def test_buy_beyond_cash_is_rejected():
    broker = PaperBroker(price_fetcher=fixed_price(1_000.0), initial_cash=500)
    order = Order(symbol="TCS", side=OrderSide.BUY, quantity=1)
    filled = broker.place_order(order)

    assert filled.status == OrderStatus.REJECTED


def test_slippage_and_commission_worsen_fill_price():
    broker = PaperBroker(price_fetcher=fixed_price(100.0), initial_cash=10_000, commission_bps=50, slippage_bps=50)
    buy = broker.place_order(Order(symbol="TCS", side=OrderSide.BUY, quantity=1))
    assert buy.filled_price > 100.0  # buys fill worse (higher) than LTP

    sell = broker.place_order(Order(symbol="TCS", side=OrderSide.SELL, quantity=1))
    assert sell.filled_price < 100.0  # sells fill worse (lower) than LTP
