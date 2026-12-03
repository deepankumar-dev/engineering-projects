"""GST-compliant tax split: CGST+SGST for an intra-state sale, IGST for
inter-state, per line item's own rate (products can carry different GST slabs)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LineItem:
    product_id: int
    name: str
    quantity: int
    unit_price: float
    gst_rate_pct: float

    @property
    def line_subtotal(self) -> float:
        return self.quantity * self.unit_price

    @property
    def line_tax(self) -> float:
        return self.line_subtotal * self.gst_rate_pct / 100


@dataclass
class InvoiceTotals:
    subtotal: float
    cgst: float
    sgst: float
    igst: float
    total: float


def compute_totals(items: list[LineItem], seller_state: str, buyer_state: str) -> InvoiceTotals:
    subtotal = sum(i.line_subtotal for i in items)
    total_tax = sum(i.line_tax for i in items)
    is_intra_state = seller_state.strip().lower() == buyer_state.strip().lower()

    if is_intra_state:
        cgst = sgst = total_tax / 2
        igst = 0.0
    else:
        cgst = sgst = 0.0
        igst = total_tax

    return InvoiceTotals(
        subtotal=round(subtotal, 2),
        cgst=round(cgst, 2),
        sgst=round(sgst, 2),
        igst=round(igst, 2),
        total=round(subtotal + total_tax, 2),
    )


def next_invoice_number(last_number: str | None, prefix: str = "INV") -> str:
    """Sequential, GST-rule-friendly invoice numbering (no gaps, no repeats)."""
    if last_number is None:
        return f"{prefix}-000001"
    seq = int(last_number.split("-")[-1]) + 1
    return f"{prefix}-{seq:06d}"
