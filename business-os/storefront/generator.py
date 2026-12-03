"""Generates a static, single-file storefront HTML page from the products
table, with a payment link per product. Wire real checkout by putting a
Razorpay/Stripe payment-link URL in `payment_link_template` (e.g. your
Razorpay Payment Links dashboard generates one URL per product)."""
from __future__ import annotations

import html
import sqlite3

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{shop_name}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body {{ font-family: system-ui, sans-serif; background: #fafafa; margin: 0; padding: 24px; }}
  h1 {{ text-align: center; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 16px; max-width: 960px; margin: 24px auto; }}
  .card {{ background: white; border-radius: 12px; padding: 16px; box-shadow: 0 1px 4px rgba(0,0,0,0.1); text-align: center; }}
  .card h3 {{ margin: 8px 0 4px; }}
  .price {{ color: #333; font-weight: 600; }}
  .buy {{ display: inline-block; margin-top: 12px; padding: 8px 16px; background: #111; color: white;
          border-radius: 6px; text-decoration: none; }}
  .out-of-stock {{ opacity: 0.5; }}
</style>
</head>
<body>
<h1>{shop_name}</h1>
<div class="grid">
{cards}
</div>
</body>
</html>
"""

CARD_TEMPLATE = """  <div class="card{extra_class}">
    <h3>{name}</h3>
    <div class="price">Rs {price:,.2f}</div>
    {buy_button}
  </div>"""


def generate_storefront(conn: sqlite3.Connection, shop_name: str,
                         payment_link_template: str = "https://rzp.io/l/{product_id}") -> str:
    products = conn.execute("SELECT id, name, price, stock_qty FROM products").fetchall()
    cards = []
    for p in products:
        in_stock = p["stock_qty"] > 0
        buy_button = (
            f'<a class="buy" href="{html.escape(payment_link_template.format(product_id=p["id"]))}">Buy now</a>'
            if in_stock else '<div>Out of stock</div>'
        )
        cards.append(CARD_TEMPLATE.format(
            extra_class="" if in_stock else " out-of-stock",
            name=html.escape(p["name"]),
            price=p["price"],
            buy_button=buy_button,
        ))
    return PAGE_TEMPLATE.format(shop_name=html.escape(shop_name), cards="\n".join(cards))
