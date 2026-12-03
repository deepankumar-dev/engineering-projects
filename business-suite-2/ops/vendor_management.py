"""#51 Vendor and purchase management with price comparison history."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class QuoteRecord:
    vendor: str
    item: str
    unit_price: float
    date: date


def best_current_vendor(quotes: list[QuoteRecord], item: str) -> QuoteRecord | None:
    item_quotes = [q for q in quotes if q.item == item]
    if not item_quotes:
        return None
    latest_by_vendor = {}
    for q in sorted(item_quotes, key=lambda q: q.date):
        latest_by_vendor[q.vendor] = q  # later dates overwrite, so this ends up as each vendor's latest quote
    return min(latest_by_vendor.values(), key=lambda q: q.unit_price)


def price_trend(quotes: list[QuoteRecord], vendor: str, item: str) -> list[tuple[str, float]]:
    filtered = sorted([q for q in quotes if q.vendor == vendor and q.item == item], key=lambda q: q.date)
    return [(q.date.isoformat(), q.unit_price) for q in filtered]


def flag_price_increases(quotes: list[QuoteRecord], threshold_pct: float = 10.0) -> list[dict]:
    flags = []
    by_vendor_item: dict[tuple[str, str], list[QuoteRecord]] = {}
    for q in quotes:
        by_vendor_item.setdefault((q.vendor, q.item), []).append(q)
    for (vendor, item), records in by_vendor_item.items():
        records.sort(key=lambda q: q.date)
        if len(records) < 2:
            continue
        change_pct = (records[-1].unit_price / records[0].unit_price - 1) * 100
        if change_pct >= threshold_pct:
            flags.append({"vendor": vendor, "item": item, "change_pct": round(change_pct, 1)})
    return flags
