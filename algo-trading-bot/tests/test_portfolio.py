import pytest

from core.order import Order, OrderSide, OrderStatus
from core.portfolio import Portfolio


def make_fill(symbol, side, qty, price):
    return Order(symbol=symbol, side=side, quantity=qty, status=OrderStatus.FILLED, filled_price=price)


def test_opening_position_sets_avg_price():
    p = Portfolio(starting_cash=100_000)
    p.on_fill(make_fill("TCS", OrderSide.BUY, 10, 100.0))
    assert p.net_position("TCS") == 10
    assert p.positions["TCS"].avg_price == pytest.approx(100.0)


def test_adding_to_position_blends_avg_price():
    p = Portfolio(starting_cash=100_000)
    p.on_fill(make_fill("TCS", OrderSide.BUY, 10, 100.0))
    p.on_fill(make_fill("TCS", OrderSide.BUY, 10, 120.0))
    assert p.net_position("TCS") == 20
    assert p.positions["TCS"].avg_price == pytest.approx(110.0)


def test_closing_position_realizes_pnl():
    p = Portfolio(starting_cash=100_000)
    p.on_fill(make_fill("TCS", OrderSide.BUY, 10, 100.0))
    p.on_fill(make_fill("TCS", OrderSide.SELL, 10, 130.0))
    assert p.net_position("TCS") == 0
    assert p.realized_pnl() == pytest.approx(300.0)


def test_partial_close_realizes_partial_pnl():
    p = Portfolio(starting_cash=100_000)
    p.on_fill(make_fill("TCS", OrderSide.BUY, 10, 100.0))
    p.on_fill(make_fill("TCS", OrderSide.SELL, 4, 150.0))
    assert p.net_position("TCS") == 6
    assert p.realized_pnl() == pytest.approx(200.0)
    assert p.positions["TCS"].avg_price == pytest.approx(100.0)


def test_unrealized_pnl_uses_current_price():
    p = Portfolio(starting_cash=100_000)
    p.on_fill(make_fill("TCS", OrderSide.BUY, 10, 100.0))
    assert p.unrealized_pnl({"TCS": 115.0}) == pytest.approx(150.0)
