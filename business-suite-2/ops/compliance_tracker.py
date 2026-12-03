"""#65 Contract and compliance tracker: renewal and deadline alerts."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class Contract:
    name: str
    counterparty: str
    expiry_date: date
    auto_renews: bool = False

    @property
    def days_to_expiry(self) -> int:
        return (self.expiry_date - date.today()).days


def upcoming_expirations(contracts: list[Contract], within_days: int = 30) -> list[Contract]:
    return sorted(
        [c for c in contracts if not c.auto_renews and 0 <= c.days_to_expiry <= within_days],
        key=lambda c: c.days_to_expiry,
    )


def overdue_contracts(contracts: list[Contract]) -> list[Contract]:
    return [c for c in contracts if not c.auto_renews and c.days_to_expiry < 0]
