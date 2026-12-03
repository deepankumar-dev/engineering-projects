"""Browser dashboard for business-suite-2 (the 20 business tools that didn't
fit business-os's invoicing/inventory/BI/storefront focus)."""
from __future__ import annotations

from datetime import date, timedelta

from flask import Flask, render_template_string, request

from ops.business_health import HealthInputs, compute_health_score
from ops.cash_flow_forecaster import forecast_runway
from ops.document_automation import generate_quote
from ops.payroll import generate_payslip
from ops.pricing_optimizer import optimize_price
from sales.crm import Lead, pipeline_summary
from sales.receivables_chaser import Invoice, chase_overdue_invoices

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

LAYOUT = """
<!DOCTYPE html><html><head><title>Business Suite 2</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 24px auto; padding: 0 16px; color: #1a1a1a; }
  nav a { margin-right: 14px; text-decoration: none; color: #0055cc; font-weight: 600; font-size: 14px; }
  h1 { margin-bottom: 4px; }
  table { border-collapse: collapse; width: 100%; margin-top: 12px; }
  th, td { text-align: left; padding: 6px 10px; border-bottom: 1px solid #ddd; }
  input, select { padding: 6px; margin: 4px 8px 4px 0; }
  button { padding: 6px 16px; background: #111; color: white; border: none; border-radius: 4px; cursor: pointer; }
  .error { color: #b00020; }
  pre { background: #f5f5f5; padding: 12px; border-radius: 6px; white-space: pre-wrap; }
</style></head><body>
<nav>
  <a href="/">Home</a>
  <a href="/payroll">Payroll</a>
  <a href="/pricing">Pricing</a>
  <a href="/health">Business Health</a>
  <a href="/cashflow">Cash Flow</a>
  <a href="/receivables">Receivables</a>
  <a href="/quote">Quote Generator</a>
</nav>
<hr>
{{ content|safe }}
</body></html>
"""


def render(content: str):
    return render_template_string(LAYOUT, content=content)


@app.route("/")
def home():
    return render("""
    <h1>Business Suite 2</h1>
    <p>20 operational tools: payroll, pricing, cash flow forecasting, receivables chasing, CRM,
    POS, restaurant management, scheduling, franchise comparison, compliance tracking, document
    automation, order aggregation, shipping comparison and more. This page covers a representative
    subset — see <code>ops/</code> and <code>sales/</code> for the rest, all independently tested.</p>
    """)


@app.route("/payroll", methods=["GET", "POST"])
def payroll():
    result_html = ""
    name, basic, hra, other, ctc = "Employee", 30000.0, 12000.0, 3000.0, 600000.0
    if request.method == "POST":
        name = request.form.get("name", name)
        basic = float(request.form.get("basic", basic))
        hra = float(request.form.get("hra", hra))
        other = float(request.form.get("other", other))
        ctc = float(request.form.get("ctc", ctc))
        try:
            slip = generate_payslip(name, basic, hra, other, ctc)
            result_html = f"""
            <h3>Payslip — {slip.employee}</h3>
            <table>
              <tr><th>Gross</th><td>{slip.gross}</td></tr>
              <tr><th>PF deduction</th><td>{slip.pf_deduction}</td></tr>
              <tr><th>ESI deduction</th><td>{slip.esi_deduction}</td></tr>
              <tr><th>Monthly TDS</th><td>{slip.monthly_tds}</td></tr>
              <tr><th>Net pay</th><td><strong>{slip.net_pay}</strong></td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Payroll Calculator</h1>
    <form method="post">
      Employee: <input name="name" value="{name}">
      Basic: <input name="basic" type="number" value="{basic}">
      HRA: <input name="hra" type="number" value="{hra}">
      Other allowances: <input name="other" type="number" value="{other}">
      Annual CTC (for TDS): <input name="ctc" type="number" value="{ctc}">
      <button type="submit">Generate payslip</button>
    </form>
    {result_html}
    """)


@app.route("/pricing", methods=["GET", "POST"])
def pricing():
    result_html = ""
    cost, ref_price, ref_demand, elasticity, competitors = 50.0, 100.0, 1000.0, -1.5, "95,105,98"
    if request.method == "POST":
        cost = float(request.form.get("cost", cost))
        ref_price = float(request.form.get("ref_price", ref_price))
        ref_demand = float(request.form.get("ref_demand", ref_demand))
        elasticity = float(request.form.get("elasticity", elasticity))
        competitors = request.form.get("competitors", competitors)
        try:
            comp_prices = [float(c) for c in competitors.split(",")]
            rec = optimize_price(cost, ref_price, ref_demand, elasticity, comp_prices)
            result_html = f"""
            <h3>Recommendation</h3>
            <table>
              <tr><th>Recommended price</th><td>{rec.recommended_price}</td></tr>
              <tr><th>Min viable price</th><td>{rec.min_viable_price}</td></tr>
              <tr><th>Competitor avg</th><td>{rec.competitor_avg}</td></tr>
              <tr><th>Expected demand</th><td>{rec.expected_demand_at_recommended}</td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Pricing Optimizer</h1>
    <form method="post">
      Cost: <input name="cost" type="number" value="{cost}" style="width:80px">
      Reference price: <input name="ref_price" type="number" value="{ref_price}" style="width:90px">
      Reference demand: <input name="ref_demand" type="number" value="{ref_demand}" style="width:90px">
      Elasticity: <input name="elasticity" type="number" step="0.1" value="{elasticity}" style="width:80px">
      Competitor prices: <input name="competitors" value="{competitors}" style="width:150px">
      <button type="submit">Optimize</button>
    </form>
    {result_html}
    """)


@app.route("/health", methods=["GET", "POST"])
def health():
    result_html = ""
    growth, margin, runway, churn = 10.0, 40.0, 9.0, 3.0
    if request.method == "POST":
        growth = float(request.form.get("growth", growth))
        margin = float(request.form.get("margin", margin))
        runway = float(request.form.get("runway", runway))
        churn = float(request.form.get("churn", churn))
        try:
            x = HealthInputs(growth, margin, runway, churn)
            r = compute_health_score(x)
            result_html = f"""
            <h3>Score: {r['overall_score']}/100 — {r['rating']}</h3>
            <table>
              <tr><th>Growth score</th><td>{r['growth_score']}</td></tr>
              <tr><th>Margin score</th><td>{r['margin_score']}</td></tr>
              <tr><th>Runway score</th><td>{r['runway_score']}</td></tr>
              <tr><th>Churn score</th><td>{r['churn_score']}</td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Business Health Dashboard</h1>
    <form method="post">
      Revenue growth %: <input name="growth" type="number" step="0.1" value="{growth}" style="width:80px">
      Gross margin %: <input name="margin" type="number" step="0.1" value="{margin}" style="width:80px">
      Cash runway (months): <input name="runway" type="number" step="0.1" value="{runway}" style="width:90px">
      Monthly churn %: <input name="churn" type="number" step="0.1" value="{churn}" style="width:80px">
      <button type="submit">Score</button>
    </form>
    {result_html}
    """)


@app.route("/cashflow", methods=["GET", "POST"])
def cashflow():
    result_html = ""
    cash, flows = 500000.0, "-2000,-1500,-3000,-1800,-2200"
    if request.method == "POST":
        cash = float(request.form.get("cash", cash))
        flows = request.form.get("flows", flows)
        try:
            daily = [float(f) for f in flows.split(",")]
            r = forecast_runway(cash, daily)
            runway_text = "infinite (cash flow positive)" if r.runway_days == float("inf") else f"{r.runway_days} days"
            result_html = f"""
            <h3>Runway</h3>
            <p>Avg daily burn: {r.avg_daily_burn}</p>
            <p>Runway: <strong>{runway_text}</strong></p>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Cash Flow Forecaster</h1>
    <form method="post">
      Current cash: <input name="cash" type="number" value="{cash}">
      Daily net cash flows (comma-separated): <input name="flows" value="{flows}" style="width:300px">
      <button type="submit">Forecast</button>
    </form>
    {result_html}
    """)


@app.route("/receivables", methods=["GET", "POST"])
def receivables():
    result_html = ""
    if request.method == "POST":
        try:
            invoices = [
                Invoice("INV1", "Aarav Retailers", 15000, date.today() - timedelta(days=5)),
                Invoice("INV2", "Zenith Traders", 30000, date.today() - timedelta(days=20)),
                Invoice("INV3", "Kavya Enterprises", 8000, date.today() - timedelta(days=45)),
            ]
            reminders = chase_overdue_invoices(invoices)
            rows = "".join(f"<tr><td>{r['invoice_no']}</td><td>{r['tone']}</td><td>{r['days_overdue']}</td>"
                            f"<td>{r['message']}</td></tr>" for r in reminders)
            result_html = f"<table><tr><th>Invoice</th><th>Tone</th><th>Days overdue</th><th>Message</th></tr>{rows}</table>"
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Receivables Chaser</h1>
    <p>Runs against 3 sample overdue invoices and drafts escalating reminders.</p>
    <form method="post"><button type="submit">Run chaser</button></form>
    {result_html}
    """)


@app.route("/quote", methods=["GET", "POST"])
def quote():
    result_html = ""
    client, items = "Acme Corp", "Website design:50000,Hosting (1 year):12000"
    if request.method == "POST":
        client = request.form.get("client", client)
        items = request.form.get("items", items)
        try:
            line_items = []
            for pair in items.split(","):
                name, price = pair.rsplit(":", 1)
                line_items.append((name.strip(), float(price)))
            quote_text = generate_quote(client, line_items)
            result_html = f"<pre>{quote_text}</pre>"
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Quote Generator</h1>
    <form method="post">
      Client: <input name="client" value="{client}">
      Line items (name:price,...): <input name="items" value="{items}" style="width:400px">
      <button type="submit">Generate</button>
    </form>
    {result_html}
    """)


if __name__ == "__main__":
    app.run(debug=False, port=5004)
