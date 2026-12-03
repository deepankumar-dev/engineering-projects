"""Creates an invoice: computes GST, persists it, and decrements stock.
E-invoice IRN generation (via a GSP like ClearTax/NIC) is a real HTTP
integration requiring paid GSP credentials — not implemented here, but this
is exactly where you'd hook it in, right after the invoice is committed.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from invoicing.gst import InvoiceTotals, LineItem, compute_totals, next_invoice_number


def create_invoice(conn: sqlite3.Connection, customer_id: int, items: list[tuple[int, int]]) -> dict:
    """items: list of (product_id, quantity)."""
    customer = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    if customer is None:
        raise ValueError(f"No customer with id {customer_id}")

    line_items = []
    for product_id, qty in items:
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise ValueError(f"No product with id {product_id}")
        if product["stock_qty"] < qty:
            raise ValueError(f"Insufficient stock for {product['name']}: have {product['stock_qty']}, need {qty}")
        line_items.append(LineItem(
            product_id=product_id, name=product["name"], quantity=qty,
            unit_price=product["price"], gst_rate_pct=product["gst_rate_pct"],
        ))

    seller_state = "Karnataka"  # your registered business state; move to config for a real deployment
    totals: InvoiceTotals = compute_totals(line_items, seller_state, customer["state"])

    last = conn.execute("SELECT invoice_no FROM invoices ORDER BY id DESC LIMIT 1").fetchone()
    invoice_no = next_invoice_number(last["invoice_no"] if last else None)

    cur = conn.execute(
        "INSERT INTO invoices (customer_id, invoice_no, date, subtotal, cgst, sgst, igst, total) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (customer_id, invoice_no, date.today().isoformat(), totals.subtotal,
         totals.cgst, totals.sgst, totals.igst, totals.total),
    )
    invoice_id = cur.lastrowid

    for li in line_items:
        conn.execute(
            "INSERT INTO invoice_items (invoice_id, product_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
            (invoice_id, li.product_id, li.quantity, li.unit_price),
        )
        conn.execute("UPDATE products SET stock_qty = stock_qty - ? WHERE id = ?", (li.quantity, li.product_id))
        conn.execute(
            "INSERT INTO stock_movements (product_id, date, quantity_change, reason) VALUES (?, ?, ?, ?)",
            (li.product_id, date.today().isoformat(), -li.quantity, f"invoice {invoice_no}"),
        )

    conn.commit()
    return {
        "invoice_no": invoice_no,
        "customer": customer["name"],
        "items": [(li.name, li.quantity, li.unit_price) for li in line_items],
        "totals": totals,
    }
