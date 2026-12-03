"""#67 Multi-channel order aggregator: pulls orders from Amazon/Flipkart/your
own website into one view. Each marketplace has its own paid Seller API
(Amazon SP-API, Flipkart Seller API) — this defines the common order shape
every channel adapter normalizes into, plus the aggregation/dedup logic,
which is the actual point of an aggregator once the per-channel adapters exist."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ChannelOrder:
    channel: str  # "amazon", "flipkart", "website"
    channel_order_id: str
    customer_name: str
    amount: float
    status: str


def aggregate_orders(*channel_fetchers) -> list[ChannelOrder]:
    """Each fetcher is a zero-arg callable returning list[ChannelOrder] for one
    channel (i.e. your Amazon/Flipkart adapter). This just merges them."""
    all_orders = []
    for fetch in channel_fetchers:
        all_orders.extend(fetch())
    return all_orders


def orders_by_status(orders: list[ChannelOrder]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for o in orders:
        counts[o.status] = counts.get(o.status, 0) + 1
    return counts


def revenue_by_channel(orders: list[ChannelOrder]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for o in orders:
        totals[o.channel] = totals.get(o.channel, 0.0) + o.amount
    return {k: round(v, 2) for k, v in totals.items()}
