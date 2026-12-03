"""Order and fill data structures shared by every broker adapter."""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


_id_counter = itertools.count(1)


@dataclass
class Order:
    symbol: str
    side: OrderSide
    quantity: int
    order_id: int = field(default_factory=lambda: next(_id_counter))
    status: OrderStatus = OrderStatus.PENDING
    requested_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    filled_price: float | None = None
    filled_at: datetime | None = None
    reject_reason: str | None = None
