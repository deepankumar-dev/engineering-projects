"""Simulated broker: fills every order immediately at the current LTP (plus
commission/slippage), tracks cash and positions in memory. No real orders ever
leave the process."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Callable

from broker.base import BrokerAdapter
from core.order import Order, OrderSide, OrderStatus


class PaperBroker(BrokerAdapter):
    def __init__(
        self,
        price_fetcher: Callable[[str], float],
        initial_cash: float = 100_000.0,
        commission_bps: float = 5.0,
        slippage_bps: float = 5.0,
    ):
        self._price_fetcher = price_fetcher
        self.cash = initial_cash
        self.commission_bps = commission_bps
        self.slippage_bps = slippage_bps
        self._positions: dict[str, int] = {}
        self.order_history: list[Order] = []

    def get_ltp(self, symbol: str) -> float:
        return self._price_fetcher(symbol)

    def get_positions(self) -> dict[str, int]:
        return dict(self._positions)

    def get_cash(self) -> float:
        return self.cash

    def place_order(self, order: Order) -> Order:
        ltp = self.get_ltp(order.symbol)
        cost_rate = (self.commission_bps + self.slippage_bps) / 10_000
        slip_direction = 1 if order.side == OrderSide.BUY else -1
        fill_price = ltp * (1 + slip_direction * cost_rate)
        notional = fill_price * order.quantity

        if order.side == OrderSide.BUY and notional > self.cash:
            order.status = OrderStatus.REJECTED
            order.reject_reason = f"Insufficient cash: need {notional:.2f}, have {self.cash:.2f}"
            self.order_history.append(order)
            return order

        current_qty = self._positions.get(order.symbol, 0)
        if order.side == OrderSide.SELL and order.quantity > current_qty:
            order.status = OrderStatus.REJECTED
            order.reject_reason = f"Insufficient position: have {current_qty}, tried to sell {order.quantity}"
            self.order_history.append(order)
            return order

        delta = order.quantity if order.side == OrderSide.BUY else -order.quantity
        self._positions[order.symbol] = current_qty + delta
        self.cash += -notional if order.side == OrderSide.BUY else notional

        order.status = OrderStatus.FILLED
        order.filled_price = fill_price
        order.filled_at = datetime.now(UTC)
        self.order_history.append(order)
        return order
