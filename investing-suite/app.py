"""Browser dashboard for investing-suite. Exposes a representative subset of
the 40 modules in markets/ and research/ — every module is also directly
usable from Python/CLI; this UI covers the ones most useful to click through."""
from __future__ import annotations

from flask import Flask, render_template_string, request

from markets.anomaly_detector import detect_anomalies
from markets.correlation import correlation_matrix, diversification_score
from markets.options_chain import average_iv, get_chain, max_pain
from markets.regime_classifier import classify_regime
from markets.risk_calculator import size_position
from markets.sip_calculator import monte_carlo_sip, sip_future_value
from research.dcf import run_dcf
from common.data import load_ohlcv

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
<!DOCTYPE html><html><head><title>Investing Suite</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 24px auto; padding: 0 16px; color: #1a1a1a; }
  nav a { margin-right: 14px; text-decoration: none; color: #0055cc; font-weight: 600; font-size: 14px; }
  h1 { margin-bottom: 4px; }
  table { border-collapse: collapse; width: 100%; margin-top: 12px; }
  th, td { text-align: left; padding: 6px 10px; border-bottom: 1px solid #ddd; }
  input, select { padding: 6px; margin: 4px 8px 4px 0; }
  button { padding: 6px 16px; background: #111; color: white; border: none; border-radius: 4px; cursor: pointer; }
  .error { color: #b00020; }
</style></head><body>
<nav>
  <a href="/">Home</a>
  <a href="/risk">Risk Calc</a>
  <a href="/sip">SIP Calc</a>
  <a href="/dcf">DCF</a>
  <a href="/correlation">Correlation</a>
  <a href="/regime">Market Regime</a>
  <a href="/anomaly">Anomaly Detector</a>
  <a href="/options">Options Chain</a>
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
    <h1>Investing Suite</h1>
    <p>40 modules covering trading platforms and investing research (position sizing, SIP/goal planning,
    DCF valuation, correlation/diversification, market regime classification, anomaly detection, options
    analytics, and more). This page covers a representative subset — see <code>markets/</code> and
    <code>research/</code> for the rest, all independently tested.</p>
    """)


@app.route("/risk", methods=["GET", "POST"])
def risk():
    result_html = ""
    account, risk_pct, entry, stop = 100_000.0, 1.0, 100.0, 95.0
    if request.method == "POST":
        account = float(request.form.get("account", account))
        risk_pct = float(request.form.get("risk_pct", risk_pct))
        entry = float(request.form.get("entry", entry))
        stop = float(request.form.get("stop", stop))
        try:
            r = size_position(account, risk_pct, entry, stop)
            result_html = f"""
            <h3>Position size</h3>
            <table>
              <tr><th>Risk amount</th><td>{r.risk_amount}</td></tr>
              <tr><th>Quantity</th><td>{r.quantity}</td></tr>
              <tr><th>Position value</th><td>{r.position_value}</td></tr>
              <tr><th>% of account</th><td>{r.position_pct_of_account}%</td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Risk / Position-Size Calculator</h1>
    <form method="post">
      Account size: <input name="account" type="number" value="{account}">
      Risk %: <input name="risk_pct" type="number" step="0.1" value="{risk_pct}" style="width:70px">
      Entry price: <input name="entry" type="number" value="{entry}" style="width:100px">
      Stop price: <input name="stop" type="number" value="{stop}" style="width:100px">
      <button type="submit">Calculate</button>
    </form>
    {result_html}
    """)


@app.route("/sip", methods=["GET", "POST"])
def sip():
    result_html = ""
    monthly, years, ret, vol = 5000.0, 10.0, 12.0, 15.0
    if request.method == "POST":
        monthly = float(request.form.get("monthly", monthly))
        years = float(request.form.get("years", years))
        ret = float(request.form.get("ret", ret))
        vol = float(request.form.get("vol", vol))
        try:
            fv = sip_future_value(monthly, ret, years)
            mc = monte_carlo_sip(monthly, years, ret, vol, simulations=1000)
            result_html = f"""
            <h3>Projection</h3>
            <table>
              <tr><th>Deterministic future value</th><td>Rs {fv:,.2f}</td></tr>
              <tr><th>Monte Carlo P10</th><td>Rs {mc.p10:,.2f}</td></tr>
              <tr><th>Monte Carlo P50 (median)</th><td>Rs {mc.p50:,.2f}</td></tr>
              <tr><th>Monte Carlo P90</th><td>Rs {mc.p90:,.2f}</td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>SIP / Goal Calculator</h1>
    <form method="post">
      Monthly investment: <input name="monthly" type="number" value="{monthly}">
      Years: <input name="years" type="number" value="{years}" style="width:70px">
      Expected annual return %: <input name="ret" type="number" step="0.1" value="{ret}" style="width:80px">
      Volatility %: <input name="vol" type="number" step="0.1" value="{vol}" style="width:80px">
      <button type="submit">Project</button>
    </form>
    {result_html}
    """)


@app.route("/dcf", methods=["GET", "POST"])
def dcf():
    result_html = ""
    fcf, growth, years, disc, term, debt, shares = 100.0, 8.0, 5, 12.0, 4.0, 50.0, 100.0
    if request.method == "POST":
        fcf = float(request.form.get("fcf", fcf))
        growth = float(request.form.get("growth", growth))
        years = int(request.form.get("years", years))
        disc = float(request.form.get("disc", disc))
        term = float(request.form.get("term", term))
        debt = float(request.form.get("debt", debt))
        shares = float(request.form.get("shares", shares))
        try:
            r = run_dcf(fcf, growth, years, disc, term, debt, shares)
            result_html = f"""
            <h3>DCF result</h3>
            <table>
              <tr><th>Enterprise value</th><td>{r.enterprise_value:,.2f}</td></tr>
              <tr><th>Equity value</th><td>{r.equity_value:,.2f}</td></tr>
              <tr><th>Value per share</th><td>{r.value_per_share}</td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>DCF Valuation</h1>
    <form method="post">
      Base FCF: <input name="fcf" type="number" value="{fcf}" style="width:90px">
      Growth %: <input name="growth" type="number" step="0.1" value="{growth}" style="width:70px">
      Years: <input name="years" type="number" value="{years}" style="width:60px">
      Discount rate %: <input name="disc" type="number" step="0.1" value="{disc}" style="width:70px">
      Terminal growth %: <input name="term" type="number" step="0.1" value="{term}" style="width:70px">
      Net debt: <input name="debt" type="number" value="{debt}" style="width:90px">
      Shares outstanding: <input name="shares" type="number" value="{shares}" style="width:100px">
      <button type="submit">Value</button>
    </form>
    {result_html}
    """)


@app.route("/correlation", methods=["GET", "POST"])
def correlation():
    result_html = ""
    symbols = "RELIANCE.NS,TCS.NS,INFY.NS,HDFCBANK.NS"
    if request.method == "POST":
        symbols = request.form.get("symbols", symbols)
        try:
            syms = [s.strip() for s in symbols.split(",")]
            matrix = correlation_matrix(syms, period="6mo")
            div = diversification_score(syms, period="6mo")
            header = "".join(f"<th>{c}</th>" for c in matrix.columns)
            rows = "".join(
                f"<tr><th>{idx}</th>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>"
                for idx, row in matrix.iterrows()
            )
            result_html = f"""
            <h3>Correlation matrix (6mo)</h3>
            <table><tr><th></th>{header}</tr>{rows}</table>
            <p>Diversification score: <strong>{div['score']}/100</strong> (avg correlation {div['avg_correlation']})</p>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Correlation &amp; Diversification</h1>
    <form method="post">
      Symbols (comma-separated): <input name="symbols" value="{symbols}" style="width:400px">
      <button type="submit">Analyze</button>
    </form>
    {result_html}
    """)


@app.route("/regime", methods=["GET", "POST"])
def regime():
    result_html = ""
    symbol = "RELIANCE.NS"
    if request.method == "POST":
        symbol = request.form.get("symbol", symbol)
        try:
            df = load_ohlcv(symbol, period="6mo")
            regimes = classify_regime(df)
            latest = regimes.dropna().iloc[-1] if not regimes.dropna().empty else "unknown"
            counts = regimes.value_counts().to_dict()
            result_html = f"""
            <h3>{symbol}</h3>
            <p>Current regime: <strong>{latest}</strong></p>
            <p>Distribution over last 6mo: {counts}</p>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Market Regime Classifier</h1>
    <form method="post">
      Symbol: <input name="symbol" value="{symbol}">
      <button type="submit">Classify</button>
    </form>
    {result_html}
    """)


@app.route("/anomaly", methods=["GET", "POST"])
def anomaly():
    result_html = ""
    symbol = "RELIANCE.NS"
    if request.method == "POST":
        symbol = request.form.get("symbol", symbol)
        try:
            df = load_ohlcv(symbol, period="3mo")
            result = detect_anomalies(df)
            flagged = result[result["anomaly"] == True].tail(10)
            if len(flagged):
                rows = "".join(
                    f"<tr><td>{idx.date()}</td><td>{row['volume_zscore']}</td><td>{row['price_return_zscore']}</td></tr>"
                    for idx, row in flagged.iterrows()
                )
                result_html = f"<table><tr><th>Date</th><th>Volume z</th><th>Price return z</th></tr>{rows}</table>"
            else:
                result_html = "<p>No anomalies detected in the last 3 months.</p>"
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Market Anomaly Detector</h1>
    <form method="post">
      Symbol: <input name="symbol" value="{symbol}">
      <button type="submit">Scan</button>
    </form>
    {result_html}
    """)


@app.route("/options", methods=["GET", "POST"])
def options():
    result_html = ""
    symbol = "AAPL"
    if request.method == "POST":
        symbol = request.form.get("symbol", symbol)
        try:
            chain = get_chain(symbol)
            mp = max_pain(chain["calls"], chain["puts"])
            iv = average_iv(chain["calls"], chain["puts"])
            result_html = f"""
            <h3>{symbol} — expiry {chain['expiry']}</h3>
            <table>
              <tr><th>Max pain strike</th><td>{mp}</td></tr>
              <tr><th>Average IV</th><td>{iv}%</td></tr>
              <tr><th>Call strikes</th><td>{len(chain['calls'])}</td></tr>
              <tr><th>Put strikes</th><td>{len(chain['puts'])}</td></tr>
            </table>
            """
        except Exception as e:
            result_html = f'<p class="error">{e} (note: NSE/BSE options chains need a paid data feed — this works for US-listed tickers like AAPL, MSFT via yfinance)</p>'
    return render(f"""
    <h1>Options Chain Analyzer</h1>
    <p><small>Works for US-listed tickers (yfinance coverage). NSE F&amp;O needs a paid feed.</small></p>
    <form method="post">
      Symbol: <input name="symbol" value="{symbol}">
      <button type="submit">Analyze</button>
    </form>
    {result_html}
    """)


if __name__ == "__main__":
    app.run(debug=False, port=5003)
