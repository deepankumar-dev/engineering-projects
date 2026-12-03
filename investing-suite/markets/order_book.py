"""#12 Order book visualizer: depth, imbalance, and a "large wall" heuristic
for possible spoofing, using Binance's free public depth endpoint (no key
needed). NSE/BSE L2 depth requires a paid broker market-data feed — swap the
fetch function for one of those and everything downstream is unchanged.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

import requests

BINANCE_DEPTH_URL = "https://api.binance.com/api/v3/depth"


@dataclass
class OrderBookLevel:
    price: float
    quantity: float


def fetch_order_book(symbol: str = "BTCUSDT", limit: int = 50) -> dict[str, list[OrderBookLevel]]:
    resp = requests.get(BINANCE_DEPTH_URL, params={"symbol": symbol, "limit": limit}, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    bids = [OrderBookLevel(float(p), float(q)) for p, q in data["bids"]]
    asks = [OrderBookLevel(float(p), float(q)) for p, q in data["asks"]]
    return {"bids": bids, "asks": asks}


def compute_imbalance(book: dict[str, list[OrderBookLevel]]) -> float:
    """Positive = more buy pressure, negative = more sell pressure. Range -1..1."""
    bid_vol = sum(l.quantity for l in book["bids"])
    ask_vol = sum(l.quantity for l in book["asks"])
    total = bid_vol + ask_vol
    return round((bid_vol - ask_vol) / total, 4) if total else 0.0


def detect_large_walls(levels: list[OrderBookLevel], size_multiple: float = 5.0) -> list[OrderBookLevel]:
    """Flags levels whose size is size_multiple x the median — a common (but not
    conclusive) signature of a spoofing wall meant to move price without filling."""
    if len(levels) < 3:
        return []
    median_qty = statistics.median(l.quantity for l in levels)
    if median_qty == 0:
        return []
    return [l for l in levels if l.quantity >= size_multiple * median_qty]
