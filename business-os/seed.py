"""Populate business.db with sample customers, products, an invoice and expenses,
so every module has real data to run against out of the box."""
from __future__ import annotations

from datetime import date, timedelta

from core.db import connect
from invoicing.service import create_invoice


def seed(path: str = "business.db"):
    conn = connect(path)

    conn.execute("DELETE FROM invoice_items")
    conn.execute("DELETE FROM invoices")
    conn.execute("DELETE FROM stock_movements")
    conn.execute("DELETE FROM expenses")
    conn.execute("DELETE FROM products")
    conn.execute("DELETE FROM customers")
    conn.commit()

    customers = [
        ("Aarav Retailers", "Karnataka", "29AAAAA0000A1Z5"),
        ("Zenith Traders", "Maharashtra", "27BBBBB0000B1Z5"),
        ("Kavya Enterprises", "Karnataka", "29CCCCC0000C1Z5"),
    ]
    for name, state, gstin in customers:
        conn.execute("INSERT INTO customers (name, state, gstin) VALUES (?, ?, ?)", (name, state, gstin))

    products = [
        ("Wireless Mouse", 799.0, 18, 150, 30),
        ("Mechanical Keyboard", 3499.0, 18, 40, 15),
        ("USB-C Hub", 1299.0, 18, 8, 20),   # deliberately below reorder point
        ("Laptop Stand", 1899.0, 18, 60, 10),
    ]
    for name, price, gst, stock, reorder in products:
        conn.execute(
            "INSERT INTO products (name, price, gst_rate_pct, stock_qty, reorder_point) VALUES (?, ?, ?, ?, ?)",
            (name, price, gst, stock, reorder),
        )
    conn.commit()

    create_invoice(conn, customer_id=1, items=[(1, 5), (2, 2)])   # Karnataka -> Karnataka (intra-state)
    create_invoice(conn, customer_id=2, items=[(3, 2), (4, 1)])   # Karnataka -> Maharashtra (inter-state)

    for days_ago, category, amount, note in [
        (10, "Rent", 25000.0, "Office rent"),
        (5, "Utilities", 4200.0, "Electricity bill"),
        (2, "Marketing", 8000.0, "Instagram ads"),
    ]:
        conn.execute(
            "INSERT INTO expenses (date, category, amount, note) VALUES (?, ?, ?, ?)",
            ((date.today() - timedelta(days=days_ago)).isoformat(), category, amount, note),
        )
    conn.commit()
    conn.close()
    print(f"Seeded {path} with {len(customers)} customers, {len(products)} products, 2 invoices, 3 expenses.")


if __name__ == "__main__":
    seed()
