"""python run_invoice.py --customer-id 1 --items 1:5,2:2"""
from __future__ import annotations

import argparse

from core.db import connect
from invoicing.service import create_invoice


def main():
    parser = argparse.ArgumentParser(description="Create a GST invoice")
    parser.add_argument("--db", default="business.db")
    parser.add_argument("--customer-id", type=int, required=True)
    parser.add_argument("--items", required=True, help="product_id:qty,product_id:qty")
    args = parser.parse_args()

    items = []
    for pair in args.items.split(","):
        pid, qty = pair.split(":")
        items.append((int(pid), int(qty)))

    conn = connect(args.db)
    invoice = create_invoice(conn, args.customer_id, items)

    print(f"\nInvoice {invoice['invoice_no']}  —  {invoice['customer']}")
    for name, qty, price in invoice["items"]:
        print(f"  {name} x{qty} @ Rs{price:.2f} = Rs{qty * price:.2f}")
    t = invoice["totals"]
    print(f"\n  Subtotal: Rs {t.subtotal:.2f}")
    print(f"  CGST: Rs {t.cgst:.2f}  SGST: Rs {t.sgst:.2f}  IGST: Rs {t.igst:.2f}")
    print(f"  Total: Rs {t.total:.2f}")


if __name__ == "__main__":
    main()
