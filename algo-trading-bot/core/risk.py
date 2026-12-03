"""Pre-trade risk checks. The engine must pass every order through here before
sending it to a broker."""
from __future__ import annotations

from dataclasses import dataclass

from core.order import Order, OrderSide


@dataclass
class RiskLimits:
    max_position_qty: int = 1000
    max_order_notional: float = 50_000.0
    max_daily_loss: float = 10_000.0


class RiskManager:
    def __init__(self, limits: RiskLimits):
        self.limits = limits
        self.realized_loss_today = 0.0

    def check(self, order: Order, ltp: float, current_qty: int) -> tuple[bool, str | None]:
        notional = ltp * order.quantity
        if notional > self.limits.max_order_notional:
            return False, f"order notional {notional:.2f} exceeds limit {self.limits.max_order_notional:.2f}"

        signed_qty = order.quantity if order.side == OrderSide.BUY else -order.quantity
        resulting_qty = current_qty + signed_qty
        if abs(resulting_qty) > self.limits.max_position_qty:
            return False, f"resulting position {resulting_qty} exceeds max {self.limits.max_position_qty}"

        if self.realized_loss_today >= self.limits.max_daily_loss:
            return False, f"daily loss limit of {self.limits.max_daily_loss:.2f} already hit"

        return True, None

    def record_realized_pnl(self, pnl: float) -> None:
        if pnl < 0:
            self.realized_loss_today += -pnl
