"""#32 Promoter/insider activity tracker and #33 shareholding pattern change
detector. NSE's insider-disclosure and shareholding-pattern filings aren't on
a free structured API, so both take disclosure records you've already pulled
(e.g. from NSE's corporate-filings CSV export or a paid data vendor) and do
the trend detection — that's the actual value-add over reading filings by hand.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class InsiderTransaction:
    date: str
    person: str
    transaction_type: str  # BUY or SELL
    quantity: int


@dataclass
class ShareholdingSnapshot:
    quarter: str
    promoter_pct: float
    fii_pct: float
    dii_pct: float
    public_pct: float


def summarize_insider_activity(transactions: list[InsiderTransaction]) -> dict:
    buys = [t for t in transactions if t.transaction_type.upper() == "BUY"]
    sells = [t for t in transactions if t.transaction_type.upper() == "SELL"]
    net_qty = sum(t.quantity for t in buys) - sum(t.quantity for t in sells)
    return {
        "total_transactions": len(transactions),
        "buy_transactions": len(buys),
        "sell_transactions": len(sells),
        "net_quantity": net_qty,
        "signal": "net accumulation" if net_qty > 0 else "net distribution" if net_qty < 0 else "neutral",
    }


def detect_shareholding_trend(snapshots: list[ShareholdingSnapshot]) -> dict:
    """snapshots must be ordered oldest -> newest."""
    if len(snapshots) < 2:
        raise ValueError("need at least 2 quarters to detect a trend")
    first, last = snapshots[0], snapshots[-1]
    fii_change = round(last.fii_pct - first.fii_pct, 2)
    dii_change = round(last.dii_pct - first.dii_pct, 2)
    promoter_change = round(last.promoter_pct - first.promoter_pct, 2)

    flags = []
    if fii_change >= 1.0:
        flags.append("FII accumulation")
    elif fii_change <= -1.0:
        flags.append("FII distribution")
    if dii_change >= 1.0:
        flags.append("DII accumulation")
    elif dii_change <= -1.0:
        flags.append("DII distribution")
    if promoter_change <= -1.0:
        flags.append("promoter stake reduction")

    return {"fii_change_pct": fii_change, "dii_change_pct": dii_change,
            "promoter_change_pct": promoter_change, "flags": flags}
