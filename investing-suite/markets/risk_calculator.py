"""#9 Position-sizing risk calculator: from account size, risk %, stop distance
and (optionally) volatility, get the right quantity to buy."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PositionSize:
    risk_amount: float
    quantity: int
    position_value: float
    position_pct_of_account: float


def size_position(account_size: float, risk_pct: float, entry_price: float, stop_price: float) -> PositionSize:
    if entry_price == stop_price:
        raise ValueError("entry_price and stop_price cannot be equal")
    risk_amount = account_size * risk_pct / 100
    risk_per_share = abs(entry_price - stop_price)
    quantity = int(risk_amount / risk_per_share)
    position_value = quantity * entry_price
    return PositionSize(
        risk_amount=round(risk_amount, 2),
        quantity=quantity,
        position_value=round(position_value, 2),
        position_pct_of_account=round(100 * position_value / account_size, 2),
    )


def size_by_volatility(account_size: float, risk_pct: float, entry_price: float,
                        atr: float, atr_multiple: float = 2.0) -> PositionSize:
    """Uses ATR * multiple as the stop distance instead of a fixed stop price —
    common when volatility should set the stop rather than a chart level."""
    stop_distance = atr * atr_multiple
    return size_position(account_size, risk_pct, entry_price, entry_price - stop_distance)
