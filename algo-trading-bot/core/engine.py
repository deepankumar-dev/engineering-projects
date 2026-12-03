"""Ties a strategy, a broker adapter, a portfolio and risk manager into a loop:
on each new bar, ask the strategy for a target position, compute the order
needed to get there, run it past risk checks, and submit it."""
from __future__ import annotations

import logging

import pandas as pd

from broker.base import BrokerAdapter
from core.order import Order, OrderSide, OrderStatus
from core.portfolio import Portfolio
from core.risk import RiskManager
from strategies.base import LiveStrategy

logger = logging.getLogger("algo_trading_bot")


class TradingEngine:
    def __init__(
        self,
        symbol: str,
        strategy: LiveStrategy,
        broker: BrokerAdapter,
        portfolio: Portfolio,
        risk: RiskManager,
        order_quantity: int = 1,
    ):
        self.symbol = symbol
        self.strategy = strategy
        self.broker = broker
        self.portfolio = portfolio
        self.risk = risk
        self.order_quantity = order_quantity

    def on_bar(self, history: pd.DataFrame) -> Order | None:
        target_signal = self.strategy.on_bar(history)
        current_qty = self.portfolio.net_position(self.symbol)
        target_qty = target_signal * self.order_quantity

        delta = target_qty - current_qty
        if delta == 0:
            return None

        side = OrderSide.BUY if delta > 0 else OrderSide.SELL
        order = Order(symbol=self.symbol, side=side, quantity=abs(delta))

        ltp = self.broker.get_ltp(self.symbol)
        ok, reason = self.risk.check(order, ltp, current_qty)
        if not ok:
            order.status = OrderStatus.REJECTED
            order.reject_reason = reason
            logger.warning("Order rejected by risk manager: %s", reason)
            return order

        filled = self.broker.place_order(order)
        if filled.status == OrderStatus.FILLED:
            self.portfolio.on_fill(filled)
            logger.info(
                "%s %d %s @ %.2f (cash=%.2f)",
                filled.side.value, filled.quantity, filled.symbol,
                filled.filled_price, self.broker.get_cash(),
            )
        else:
            logger.warning("Order not filled: %s", filled.reject_reason)
        return filled
