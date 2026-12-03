"""Browser dashboard for the business OS: invoicing, reorder forecasting,
BI queries and the storefront, all from one Flask app."""
from __future__ import annotations

from flask import Flask, render_template_string, request

from bi.query import ask
from core.db import connect
from inventory.forecasting import forecast_reorder
from invoicing.service import create_invoice
from storefront.generator import generate_storefront

app = Flask(__name__)

# --- fx3d: shared 3D/animation UI layer ---
def _fx3d_load():
    import sys, os
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        p = os.path.join(d, "_shared3d")
        if os.path.isdir(p):
            sys.path.insert(0, p)
            import fx3d
            return fx3d
        d = os.path.dirname(d)
try:
    _fx = _fx3d_load()
    _fx.install_flask(app)
except Exception:
    pass
# --- end fx3d ---
DB_PATH = "business.db"

LAYOUT = """
<!DOCTYPE html><html><head><title>Business OS</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 24px auto; padding: 0 16px; color: #1a1a1a; }
  nav a { margin-right: 16px; text-decoration: none; color: #0055cc; font-weight: 600; }
  h1 { margin-bottom: 4px; }
  table { border-collapse: collapse; width: 100%; margin-top: 12px; }
  th, td { text-align: left; padding: 6px 10px; border-bottom: 1px solid #ddd; }
  input, select, textarea { padding: 6px; margin: 4px 8px 4px 0; }
  button { padding: 6px 16px; background: #111; color: white; border: none; border-radius: 4px; cursor: pointer; }
  .error { color: #b00020; }
</style></head><body>
<nav>
  <a href="/">Home</a>
  <a href="/invoice">Invoicing</a>
  <a href="/reorder">Inventory</a>
  <a href="/bi">Ask the Data</a>
  <a href="/storefront">Storefront</a>
</nav>
<hr>
{{ content|safe }}
</body></html>
"""


def render(content: str):
    return render_template_string(LAYOUT, content=content)


def products_table():
    conn = connect(DB_PATH)
    rows = conn.execute("SELECT id, name, price, stock_qty, reorder_point FROM products").fetchall()
    body = "".join(
        f"<tr><td>{r['id']}</td><td>{r['name']}</td><td>{r['price']:.2f}</td>"
        f"<td>{r['stock_qty']}</td><td>{r['reorder_point']}</td></tr>" for r in rows
    )
    return f"<table><tr><th>ID</th><th>Product</th><th>Price</th><th>Stock</th><th>Reorder at</th></tr>{body}</table>"


def customers_table():
    conn = connect(DB_PATH)
    rows = conn.execute("SELECT id, name, state FROM customers").fetchall()
    body = "".join(f"<tr><td>{r['id']}</td><td>{r['name']}</td><td>{r['state']}</td></tr>" for r in rows)
    return f"<table><tr><th>ID</th><th>Customer</th><th>State</th></tr>{body}</table>"


@app.route("/")
def home():
    return render(f"""
    <h1>Business OS</h1>
    <p>GST invoicing, inventory reorder forecasting, plain-English BI, and a storefront builder —
    one shared SQLite database.</p>
    <h3>Customers</h3>{customers_table()}
    <h3>Products</h3>{products_table()}
    <p><em>Run <code>python seed.py</code> from the terminal to reset/reseed this data.</em></p>
    """)


@app.route("/invoice", methods=["GET", "POST"])
def invoice():
    result_html = ""
    customer_id, items_str = 1, "1:2,2:1"
    if request.method == "POST":
        customer_id = int(request.form.get("customer_id", customer_id))
        items_str = request.form.get("items", items_str)
        try:
            items = []
            for pair in items_str.split(","):
                pid, qty = pair.split(":")
                items.append((int(pid), int(qty)))
            conn = connect(DB_PATH)
            inv = create_invoice(conn, customer_id, items)
            lines = "".join(
                f"<tr><td>{name}</td><td>{qty}</td><td>{price:.2f}</td><td>{qty * price:.2f}</td></tr>"
                for name, qty, price in inv["items"]
            )
            t = inv["totals"]
            result_html = f"""
            <h3>Invoice {inv['invoice_no']} — {inv['customer']}</h3>
            <table><tr><th>Item</th><th>Qty</th><th>Unit price</th><th>Line total</th></tr>{lines}</table>
            <p>Subtotal: Rs {t.subtotal:.2f} | CGST: Rs {t.cgst:.2f} | SGST: Rs {t.sgst:.2f} |
               IGST: Rs {t.igst:.2f} | <strong>Total: Rs {t.total:.2f}</strong></p>
            """
        except Exception as e:
            result_html = f'<p class="error">Error: {e}</p>'

    return render(f"""
    <h1>Invoicing</h1>
    {customers_table()}
    {products_table()}
    <form method="post">
      Customer ID: <input name="customer_id" type="number" value="{customer_id}" style="width:70px">
      Items (product_id:qty,...): <input name="items" value="{items_str}" style="width:200px">
      <button type="submit">Create invoice</button>
    </form>
    {result_html}
    """)


@app.route("/reorder", methods=["GET", "POST"])
def reorder():
    result_html = ""
    product_id, lead_time = 3, 7
    if request.method == "POST":
        product_id = int(request.form.get("product_id", product_id))
        lead_time = int(request.form.get("lead_time", lead_time))
        try:
            conn = connect(DB_PATH)
            product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            if product is None:
                raise ValueError(f"No product with id {product_id}")
            movements = conn.execute(
                "SELECT quantity_change FROM stock_movements WHERE product_id = ? AND quantity_change < 0",
                (product_id,),
            ).fetchall()
            demand = [abs(m["quantity_change"]) for m in movements] or [2, 3, 1, 4, 2, 3, 2]
            rec = forecast_reorder(demand, current_stock=product["stock_qty"], lead_time_days=lead_time)
            result_html = f"""
            <h3>{product['name']} (current stock: {product['stock_qty']})</h3>
            <table>
              <tr><th>Avg daily demand</th><td>{rec.avg_daily_demand}</td></tr>
              <tr><th>Safety stock</th><td>{rec.safety_stock}</td></tr>
              <tr><th>Reorder point</th><td>{rec.reorder_point}</td></tr>
              <tr><th>Days of stock left</th><td>{rec.days_of_stock_left}</td></tr>
              <tr><th>Suggested order qty</th><td>{rec.suggested_order_qty}</td></tr>
              <tr><th>Stockout risk</th><td>{'YES — reorder now' if rec.stockout_risk else 'no'}</td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">Error: {e}</p>'

    return render(f"""
    <h1>Inventory Reorder Forecast</h1>
    {products_table()}
    <form method="post">
      Product ID: <input name="product_id" type="number" value="{product_id}" style="width:70px">
      Lead time (days): <input name="lead_time" type="number" value="{lead_time}" style="width:70px">
      <button type="submit">Forecast</button>
    </form>
    {result_html}
    """)


@app.route("/bi", methods=["GET", "POST"])
def bi():
    result_html = ""
    question = "total revenue"
    if request.method == "POST":
        question = request.form.get("question", question)
        try:
            conn = connect(DB_PATH)
            result = ask(conn, question)
            result_html = f"<h3>Answer</h3><p>{result.answer}</p><p><small>SQL: <code>{result.sql}</code></small></p>"
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'

    return render(f"""
    <h1>Ask the Data</h1>
    <p>Try: total revenue, total expenses, profit, top 5 customers, low stock products, best selling products.</p>
    <form method="post">
      <input name="question" value="{question}" style="width:400px">
      <button type="submit">Ask</button>
    </form>
    {result_html}
    """)


@app.route("/storefront")
def storefront():
    conn = connect(DB_PATH)
    return generate_storefront(conn, "Aarav Electronics")


if __name__ == "__main__":
    app.run(debug=False, port=5002)
