import pytest

from invoicing.gst import LineItem, compute_totals, next_invoice_number


def test_intra_state_splits_into_cgst_and_sgst():
    items = [LineItem(1, "Widget", 10, 100.0, 18.0)]  # subtotal 1000, tax 180
    totals = compute_totals(items, seller_state="Karnataka", buyer_state="Karnataka")
    assert totals.cgst == pytest.approx(90.0)
    assert totals.sgst == pytest.approx(90.0)
    assert totals.igst == 0.0
    assert totals.total == pytest.approx(1180.0)


def test_inter_state_uses_igst_only():
    items = [LineItem(1, "Widget", 10, 100.0, 18.0)]
    totals = compute_totals(items, seller_state="Karnataka", buyer_state="Maharashtra")
    assert totals.cgst == 0.0
    assert totals.sgst == 0.0
    assert totals.igst == pytest.approx(180.0)
    assert totals.total == pytest.approx(1180.0)


def test_mixed_gst_rates_across_line_items():
    items = [
        LineItem(1, "A", 1, 1000.0, 5.0),   # tax 50
        LineItem(2, "B", 1, 1000.0, 18.0),  # tax 180
    ]
    totals = compute_totals(items, "Karnataka", "Karnataka")
    assert totals.subtotal == pytest.approx(2000.0)
    assert totals.cgst == pytest.approx(115.0)  # (50+180)/2
    assert totals.total == pytest.approx(2230.0)


def test_invoice_numbering_starts_at_1_and_increments():
    first = next_invoice_number(None)
    assert first == "INV-000001"
    second = next_invoice_number(first)
    assert second == "INV-000002"
