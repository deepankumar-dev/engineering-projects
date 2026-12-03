"""#68 Shipping and logistics comparison: compares courier rates and delivery
times from a rate table you maintain (courier APIs like Delhivery/Shiprocket
need paid accounts; this is the comparison logic that sits on top of whichever
rate source you plug in)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class CourierRate:
    courier: str
    weight_slab_kg: float
    rate_per_slab: float
    estimated_days: int


def cheapest_courier(rates: list[CourierRate], weight_kg: float) -> CourierRate | None:
    eligible = [r for r in rates if r.weight_slab_kg >= weight_kg]
    return min(eligible, key=lambda r: r.rate_per_slab) if eligible else None


def fastest_courier(rates: list[CourierRate], weight_kg: float) -> CourierRate | None:
    eligible = [r for r in rates if r.weight_slab_kg >= weight_kg]
    return min(eligible, key=lambda r: r.estimated_days) if eligible else None


def compare_all(rates: list[CourierRate], weight_kg: float) -> list[dict]:
    eligible = [r for r in rates if r.weight_slab_kg >= weight_kg]
    return sorted(
        [{"courier": r.courier, "rate": r.rate_per_slab, "estimated_days": r.estimated_days} for r in eligible],
        key=lambda r: (r["rate"], r["estimated_days"]),
    )
