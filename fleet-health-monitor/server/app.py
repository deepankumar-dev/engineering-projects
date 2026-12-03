"""
Fleet Health Monitor — Server
Receives health reports from the agent running on each machine, stores the
latest per-machine report in SQLite, and serves a simple dashboard so an
admin can see at a glance which machines have low disk space, worn
batteries, or other flagged issues.

Auth model: a single shared bearer token (FLEET_API_KEY). This is a minimal
model appropriate for a trusted LAN / small office — for a real deployment,
issue a distinct API key per device and put this behind HTTPS/a reverse
proxy, so one leaked laptop can't be used to poison other machines' history
or be revoked without rotating everyone's key.
"""
import json
import os
import sqlite3
import time

from flask import Flask, jsonify, render_template_string, request

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "fleet.db")
API_KEY = os.environ.get("FLEET_API_KEY", "changeme-dev-key")

app = Flask(__name__)


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS reports (
        hostname TEXT, ts REAL, overall_score INTEGER, payload TEXT
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_host_ts ON reports(hostname, ts)")
    conn.commit()
    conn.close()


def check_auth(req):
    return req.headers.get("Authorization", "") == f"Bearer {API_KEY}"


def latest_reports():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("""
        SELECT r.hostname, r.ts, r.overall_score, r.payload
        FROM reports r
        JOIN (SELECT hostname, MAX(ts) AS max_ts FROM reports GROUP BY hostname) latest
          ON r.hostname = latest.hostname AND r.ts = latest.max_ts
        ORDER BY r.overall_score ASC
    """).fetchall()
    conn.close()
    return rows


@app.route("/api/report", methods=["POST"])
def api_report():
    if not check_auth(request):
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(force=True, silent=True)
    if not data or "hostname" not in data:
        return jsonify({"error": "bad payload — must include hostname"}), 400
    conn = sqlite3.connect(DB_PATH)
    conn.execute("INSERT INTO reports VALUES (?, ?, ?, ?)",
                 (data["hostname"], data.get("timestamp", time.time()),
                  data.get("overall_score"), json.dumps(data)))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


@app.route("/api/machines")
def api_machines():
    if not check_auth(request):
        return jsonify({"error": "unauthorized"}), 401
    machines = []
    for hostname, ts, score, payload in latest_reports():
        machines.append({
            "hostname": hostname,
            "last_seen": ts,
            "overall_score": score,
            "areas": json.loads(payload).get("areas", {}),
        })
    return jsonify(machines)


DASHBOARD_HTML = """
<!doctype html>
<title>Fleet Health Monitor</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body { font-family: system-ui, sans-serif; margin: 2rem; background: #0b0e14; color: #e6e6e6; }
  h1 { font-size: 1.4rem; }
  table { border-collapse: collapse; width: 100%; margin-top: 1rem; }
  th, td { padding: .5rem .75rem; border-bottom: 1px solid #2a2f3a; text-align: left; }
  th { color: #9aa4b2; font-weight: 600; font-size: .85rem; text-transform: uppercase; }
  .badge { padding: .15rem .55rem; border-radius: 4px; font-weight: 700; }
  .good { background: #17593a; color: #b7f5ce; }
  .warn { background: #6b551a; color: #ffe6a3; }
  .bad  { background: #6b2323; color: #ffc4c4; }
  .empty { color: #9aa4b2; margin-top: 1rem; }
</style>
<h1>Fleet Health Monitor</h1>
<p>{{ machines|length }} machine(s) reporting.</p>
{% if machines %}
<table>
  <tr><th>Hostname</th><th>Score</th><th>Last seen</th><th>Worst area</th></tr>
  {% for m in machines %}
  <tr>
    <td>{{ m.hostname }}</td>
    <td><span class="badge {{ m.cls }}">{{ m.overall_score }}</span></td>
    <td>{{ m.last_seen_str }}</td>
    <td>{{ m.worst_area }}</td>
  </tr>
  {% endfor %}
</table>
{% else %}
<p class="empty">No agents have reported in yet. Run the agent on a machine pointed at this server.</p>
{% endif %}
"""


@app.route("/")
def index():
    machines = []
    for hostname, ts, score, payload in latest_reports():
        areas = json.loads(payload).get("areas", {})
        worst = min(areas.items(), key=lambda kv: kv[1]["score"])[0] if areas else "-"
        cls = "good" if (score or 0) >= 85 else ("warn" if (score or 0) >= 60 else "bad")
        machines.append({
            "hostname": hostname,
            "overall_score": score,
            "last_seen_str": time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)),
            "worst_area": worst,
            "cls": cls,
        })
    return render_template_string(DASHBOARD_HTML, machines=machines)


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("FLEET_PORT", "5000"))
    print(f"Fleet Health Monitor server starting on http://0.0.0.0:{port}")
    print(f"API key: {'(set via FLEET_API_KEY)' if 'FLEET_API_KEY' in os.environ else '(using dev default — set FLEET_API_KEY for real use!)'}")
    app.run(host="0.0.0.0", port=port)
