"""#52 POS system for small retail with offline-first sync: sales are recorded
locally first (so a register keeps working with no internet), each tagged
with a UUID so sync is idempotent, then pushed to the "server" store in a batch."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SaleRecord:
    item: str
    quantity: int
    unit_price: float
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    synced: bool = False

    @property
    def total(self) -> float:
        return round(self.quantity * self.unit_price, 2)


class OfflineFirstPOS:
    def __init__(self):
        self._local_queue: list[SaleRecord] = []
        self._synced_ids: set[str] = set()

    def record_sale(self, item: str, quantity: int, unit_price: float) -> SaleRecord:
        sale = SaleRecord(item=item, quantity=quantity, unit_price=unit_price)
        self._local_queue.append(sale)
        return sale

    def pending_sync_count(self) -> int:
        return sum(1 for s in self._local_queue if not s.synced)

    def sync(self, remote_store: list[dict]) -> int:
        """Pushes unsynced sales to remote_store (a list standing in for a server
        table); idempotent by id, so calling sync() repeatedly (e.g. after
        connectivity drops mid-sync) never double-counts a sale."""
        pushed = 0
        for sale in self._local_queue:
            if sale.synced or sale.id in self._synced_ids:
                continue
            remote_store.append({"id": sale.id, "item": sale.item, "quantity": sale.quantity,
                                  "unit_price": sale.unit_price, "total": sale.total, "timestamp": sale.timestamp})
            sale.synced = True
            self._synced_ids.add(sale.id)
            pushed += 1
        return pushed

    def daily_total(self) -> float:
        return round(sum(s.total for s in self._local_queue), 2)
