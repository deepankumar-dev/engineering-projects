"""Tracks positions, average cost and realized/unrealized P&L independent of
whichever broker is executing fills."""
from __future__ import annotations

from dataclasses import dataclass, field

from core.order import Order, OrderSide


@dataclass
class Position:
    quantity: int = 0
    avg_price: float = 0.0
    realized_pnl: float = 0.0


class Portfolio:
    def __init__(self, starting_cash: float):
        self.starting_cash = starting_cash
        self.positions: dict[str, Position] = {}

    def on_fill(self, order: Order) -> None:
        pos = self.positions.setdefault(order.symbol, Position())
        signed_qty = order.quantity if order.side == OrderSide.BUY else -order.quantity

        if pos.quantity == 0 or (pos.quantity > 0) == (signed_qty > 0):
            # adding to (or opening) a position: blend average price
            new_qty = pos.quantity + signed_qty
            if new_qty != 0:
                pos.avg_price = (pos.avg_price * pos.quantity + order.filled_price * signed_qty) / new_qty
            pos.quantity = new_qty
        else:
            # reducing or flipping a position: realize P&L on the closed portion
            closing_qty = min(abs(signed_qty), abs(pos.quantity))
            direction = 1 if pos.quantity > 0 else -1
            pos.realized_pnl += direction * closing_qty * (order.filled_price - pos.avg_price)
            pos.quantity += signed_qty
            if pos.quantity == 0:
                pos.avg_price = 0.0
            elif (pos.quantity > 0) != (direction > 0):
                # flipped sides: remaining quantity opens a fresh position at fill price
                pos.avg_price = order.filled_price

    def unrealized_pnl(self, prices: dict[str, float]) -> float:
        total = 0.0
        for symbol, pos in self.positions.items():
            if pos.quantity != 0 and symbol in prices:
                total += pos.quantity * (prices[symbol] - pos.avg_price)
        return total

    def realized_pnl(self) -> float:
        return sum(p.realized_pnl for p in self.positions.values())

    def net_position(self, symbol: str) -> int:
        return self.positions.get(symbol, Position()).quantity
