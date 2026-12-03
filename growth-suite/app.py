"""Browser dashboard for growth-suite."""
from __future__ import annotations

from flask import Flask, render_template_string, request

from core.breathing import generate_session, recommend_pattern, session_duration_seconds
from core.life_dashboard import LifeDomainScore, weekly_review
from core.reframe import reframe
from core.values import ValueProfile, generate_affirmations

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
<!DOCTYPE html><html><head><title>Growth Suite</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 24px auto; padding: 0 16px; color: #1a1a1a; }
  nav a { margin-right: 14px; text-decoration: none; color: #0055cc; font-weight: 600; font-size: 14px; }
  h1 { margin-bottom: 4px; }
  table { border-collapse: collapse; width: 100%; margin-top: 12px; }
  th, td { text-align: left; padding: 6px 10px; border-bottom: 1px solid #ddd; }
  input, textarea, select { padding: 6px; margin: 4px 8px 4px 0; }
  textarea { width: 100%; }
  button { padding: 6px 16px; background: #111; color: white; border: none; border-radius: 4px; cursor: pointer; }
  .error { color: #b00020; }
  .prompt { background: #fff8e1; padding: 10px; border-radius: 6px; margin: 6px 0; }
</style></head><body>
<nav>
  <a href="/">Home</a>
  <a href="/reframe">Reframe Assistant</a>
  <a href="/breathing">Breathing Companion</a>
  <a href="/affirmations">Affirmations</a>
  <a href="/life-dashboard">Life Dashboard</a>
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
    <h1>Growth Suite</h1>
    <p>15 positivity/habit tools: daily reflection journal, mood tracker, habit builder with honest
    relapse handling, win logger, CBT-style reframe assistant, values-based affirmations, focus timer,
    digital wellbeing coach, goal decomposition, accountability partnerships, breathing companion,
    letters to future self, and a life-balance dashboard.</p>
    """)


@app.route("/reframe", methods=["GET", "POST"])
def reframe_page():
    result_html = ""
    thought = "I always mess everything up, this is a disaster and everyone thinks I'm a failure."
    if request.method == "POST":
        thought = request.form.get("thought", thought)
        try:
            result = reframe(thought)
            distortions = ", ".join(result.distortions_detected) or "none detected"
            prompts = "".join(f'<div class="prompt">{p}</div>' for p in result.prompts)
            result_html = f"<p>Distortions detected: <strong>{distortions}</strong></p>{prompts}"
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Reframe Assistant</h1>
    <form method="post">
      <textarea name="thought" rows="3">{thought}</textarea>
      <button type="submit">Reframe</button>
    </form>
    {result_html}
    """)


@app.route("/breathing", methods=["GET", "POST"])
def breathing():
    result_html = ""
    stress = 5
    if request.method == "POST":
        stress = int(request.form.get("stress", stress))
        try:
            pattern = recommend_pattern(stress)
            duration = session_duration_seconds(pattern, cycles=4)
            phases = generate_session(pattern, cycles=1)
            phase_list = "".join(f"<li>{p.phase} — {p.seconds}s</li>" for p in phases)
            result_html = f"""
            <h3>Recommended: {pattern} breathing</h3>
            <p>Full session (4 cycles): {duration} seconds</p>
            <p>One cycle:</p><ul>{phase_list}</ul>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Breathing Companion</h1>
    <form method="post">
      Stress level (1-10): <input name="stress" type="number" min="1" max="10" value="{stress}" style="width:60px">
      <button type="submit">Get a session</button>
    </form>
    {result_html}
    """)


@app.route("/affirmations", methods=["GET", "POST"])
def affirmations():
    result_html = ""
    values, goals = "honesty, growth, family", "run a marathon, start a business"
    if request.method == "POST":
        values = request.form.get("values", values)
        goals = request.form.get("goals", goals)
        try:
            profile = ValueProfile(values=[v.strip() for v in values.split(",")],
                                    goals=[g.strip() for g in goals.split(",")])
            affs = generate_affirmations(profile, n=5)
            result_html = "<ul>" + "".join(f"<li>{a}</li>" for a in affs) + "</ul>"
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Personalised Affirmations</h1>
    <form method="post">
      Your values (comma-separated): <input name="values" value="{values}" style="width:300px">
      Your goals (comma-separated): <input name="goals" value="{goals}" style="width:300px">
      <button type="submit">Generate</button>
    </form>
    {result_html}
    """)


@app.route("/life-dashboard", methods=["GET", "POST"])
def life_dashboard_page():
    result_html = ""
    health, finance, learning, relationships = 7.0, 5.0, 6.0, 8.0
    if request.method == "POST":
        health = float(request.form.get("health", health))
        finance = float(request.form.get("finance", finance))
        learning = float(request.form.get("learning", learning))
        relationships = float(request.form.get("relationships", relationships))
        try:
            scores = [LifeDomainScore("health", health), LifeDomainScore("finance", finance),
                      LifeDomainScore("learning", learning), LifeDomainScore("relationships", relationships)]
            r = weekly_review(scores)
            result_html = f"""
            <h3>Overall balance: {r['overall_balance_score']}/10</h3>
            <p>Strongest: {r['strongest_domain']} | Weakest: {r['weakest_domain']}</p>
            <p class="prompt">{r['focus_suggestion']}</p>
            """
        except Exception as e:
            result_html = f'<p class="error">{e}</p>'
    return render(f"""
    <h1>Life Dashboard — Weekly Review</h1>
    <form method="post">
      Health (0-10): <input name="health" type="number" step="0.5" value="{health}" style="width:70px">
      Finance (0-10): <input name="finance" type="number" step="0.5" value="{finance}" style="width:70px">
      Learning (0-10): <input name="learning" type="number" step="0.5" value="{learning}" style="width:70px">
      Relationships (0-10): <input name="relationships" type="number" step="0.5" value="{relationships}" style="width:70px">
      <button type="submit">Review</button>
    </form>
    {result_html}
    """)


if __name__ == "__main__":
    app.run(debug=False, port=5006)
