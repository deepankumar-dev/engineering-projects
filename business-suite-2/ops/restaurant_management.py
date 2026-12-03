"""#53 Restaurant management: orders, table turnover, inventory depletion and
waste tracking, in one lightweight in-memory model."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class OrderItem:
    dish: str
    quantity: int


@dataclass
class TableSession:
    table_no: int
    seated_at: datetime
    orders: list[OrderItem] = field(default_factory=list)
    cleared_at: datetime | None = None

    @property
    def turn_minutes(self) -> float | None:
        if self.cleared_at is None:
            return None
        return round((self.cleared_at - self.seated_at).total_seconds() / 60, 1)


def average_table_turn(sessions: list[TableSession]) -> float | None:
    completed = [s.turn_minutes for s in sessions if s.turn_minutes is not None]
    return round(sum(completed) / len(completed), 1) if completed else None


def deplete_inventory(inventory: dict[str, float], recipe: dict[str, dict[str, float]],
                       orders: list[OrderItem]) -> dict[str, float]:
    """recipe: {dish: {ingredient: qty_per_dish}}. Returns updated inventory."""
    updated = dict(inventory)
    for order in orders:
        for ingredient, qty_per_dish in recipe.get(order.dish, {}).items():
            updated[ingredient] = updated.get(ingredient, 0.0) - qty_per_dish * order.quantity
    return updated


def waste_report(inventory_start: dict[str, float], inventory_end: dict[str, float],
                  sold_consumption: dict[str, float]) -> dict[str, float]:
    """Waste = what actually left inventory minus what recipes say should have
    been consumed by sales — the gap is spoilage, over-portioning, or theft."""
    waste = {}
    for ingredient in inventory_start:
        actual_used = inventory_start[ingredient] - inventory_end.get(ingredient, inventory_start[ingredient])
        expected_used = sold_consumption.get(ingredient, 0.0)
        waste[ingredient] = round(actual_used - expected_used, 2)
    return waste
