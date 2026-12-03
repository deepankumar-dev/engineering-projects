"""
Laptop Health Dashboard
Rolls up Battery Health Predictor, Startup & Bloat Auditor, Laptop Security
Scorecard, Thermal Guardian and a disk free-space/SMART check into one
overall health score, printed to the console (and optionally saved as a
one-page HTML report for a "weekly summary").

This does not re-implement those checks — it imports the sibling project
scripts directly (via importlib, since they aren't installed packages) and
calls their existing functions, so a fix made in one tool is automatically
reflected here too.
"""
import argparse
import datetime as dt
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECTS_DIR = os.path.dirname(HERE)
DATA_DIR = os.path.join(HERE, "data")

# Prevents spawned console subprocesses (powershell) from attaching a
# visible console window. Without this, running under Task Scheduler (no
# interactive desktop session) can cause a console control event to
# propagate and kill the whole process tree with STATUS_CONTROL_C_EXIT —
# the dashboard would then silently fail every scheduled run despite
# working fine interactively.
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
HISTORY_JSON = os.path.join(DATA_DIR, "score_history.json")


def load_sibling_module(rel_path, name):
    path = os.path.join(PROJECTS_DIR, rel_path)
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        return mod
    except Exception as exc:
        print(f"  (warning: failed to load {name}: {exc})")
        return None


def verdict(score):
    if score >= 90:
        return "Excellent"
    if score >= 75:
        return "Good"
    if score >= 60:
        return "Fair"
    return "Needs attention"


def badge(score):
    if score >= 85:
        return "[OK]  "
    if score >= 60:
        return "[WARN]"
    return "[BAD] "


# ---------------------------------------------------------------- Storage --
def check_storage():
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    usage = shutil.disk_usage(drive)
    pct_free = usage.free / usage.total * 100
    gb_free = usage.free / (1024 ** 3)
    gb_total = usage.total / (1024 ** 3)
    if pct_free > 20:
        score = 100
    elif pct_free > 10:
        score = 70
    else:
        score = 40
    detail = f"{gb_free:.1f} GB free of {gb_total:.1f} GB ({pct_free:.0f}%) on {drive}"
    fixes = []
    if score < 100:
        fixes.append(f"Free up disk space on {drive} — only {pct_free:.0f}% free. "
                      f"Run smart-storage-doctor/storage_doctor.py for a breakdown.")
    return score, detail, fixes


# ---------------------------------------------------------------- Battery --
def check_battery():
    mod = load_sibling_module("battery-health-predictor/battery_health.py", "battery_health")
    if mod is None:
        return None  # desktop / module missing — skip, don't fake a score
    try:
        report_ok = mod.generate_powercfg_report()
        rows = mod.parse_powercfg_report() if report_ok else []
        if not rows:
            live = mod.sample_live_battery()
            if live is None:
                return None  # no battery — desktop
            rows = [live]
        history = mod.load_history() + rows
        mod.save_history(history)
        history = mod.load_history()
        design, fcc = history[-1][1], history[-1][2]
        health_pct = fcc / design * 100
    except Exception as exc:
        return 50, f"Could not read battery data ({exc}).", []
    if health_pct >= 80:
        score = 100
    elif health_pct >= 70:
        score = 70
    else:
        score = 40
    detail = f"{health_pct:.1f}% of design capacity remaining"
    fixes = []
    if health_pct < 80:
        fixes.append("Battery health is below 80% — consider a manufacturer charge "
                      "limiter (e.g. Lenovo Vantage) at ~80% to slow further wear.")
    return score, detail, fixes


# ---------------------------------------------------------------- Startup --
def check_startup():
    mod = load_sibling_module("startup-bloat-auditor/startup_auditor.py", "startup_auditor")
    if mod is None or platform.system() != "Windows":
        return 100, "Not checked (module unavailable or non-Windows).", []
    items = mod.read_run_keys() + mod.read_startup_folders() + mod.read_auto_services()
    heavy = [i for i in items if i["score"] >= 80]
    score = max(0, 100 - 15 * len(heavy))
    detail = f"{len(items)} login items / auto-start services, {len(heavy)} heavy third-party ones"
    fixes = []
    if heavy:
        names = ", ".join(i["name"] for i in heavy[:5])
        fixes.append(f"Disable heavy startup items via Task Manager > Startup: {names}")
    return score, detail, fixes


# ---------------------------------------------------------------- Security --
def check_security():
    mod = load_sibling_module("laptop-security-scorecard/security_scorecard.py", "security_scorecard")
    if mod is None or platform.system() != "Windows":
        return 100, "Not checked (module unavailable or non-Windows).", []
    total = 0
    max_total = sum(mod.CHECK_WEIGHTS.values())
    all_fixes = []
    for _, fn in mod.CHECKS:
        s, _, fixes = fn()
        total += s
        all_fixes.extend(fixes)
    score = round(100 * total / max_total)
    detail = f"Security scorecard: {score}/100"
    return score, detail, all_fixes[:3]


# ---------------------------------------------------------------- Thermal --
def check_thermal():
    mod = load_sibling_module("thermal-guardian/thermal_guardian.py", "thermal_guardian")
    if mod is None:
        return 100, "Not checked (module unavailable).", []
    t = mod.check_throttling()
    if t is None:
        return 100, "CPU frequency info unavailable.", []
    if t["throttling"]:
        return 60, f"Throttling: running at {t['ratio']*100:.0f}% of max clock.", \
            ["CPU appears throttled right now — check for blocked vents or a heavy background process."]
    return 100, f"Running at {t['ratio']*100:.0f}% of max clock ({t['current_mhz']}MHz), no throttling.", []


# -------------------------------------------------------------- Disk health --
def check_disk_health():
    if platform.system() != "Windows":
        return 100, "Not checked (non-Windows).", []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-PhysicalDisk | Select FriendlyName,HealthStatus | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=20, creationflags=_NO_WINDOW,
        ).stdout.strip()
        disks = json.loads(out) if out else []
        if isinstance(disks, dict):
            disks = [disks]
    except Exception:
        return 70, "Could not query physical disk health.", []
    if not disks:
        return 70, "No physical disk health data returned.", []
    unhealthy = [d for d in disks if d.get("HealthStatus") not in ("Healthy",)]
    score = 100 if not unhealthy else 30
    names = ", ".join(f"{d['FriendlyName']}={d['HealthStatus']}" for d in disks)
    fixes = [] if not unhealthy else ["Back up your data now — a physical disk is reporting non-Healthy status."]
    return score, names, fixes


# ------------------------------------------------------------- Performance --
def check_performance():
    mod = load_sibling_module("ai-performance-diagnostician/diagnose.py", "diagnose")
    if mod is None:
        return 100, "Not checked (module unavailable).", []
    m = mod.gather_metrics()
    causes = mod.rule_based_diagnosis(m)
    top = causes[0]
    name, severity, detail, fixes = top
    if name == "No major bottleneck detected":
        return 100, detail, []
    score = max(0, 100 - severity * 10)
    return score, f"{name}: {detail}", fixes[:2]


# ---------------------------------------------------------------- Anomaly --
def check_anomaly():
    mod = load_sibling_module("anomaly-malware-detector/anomaly_detector.py", "anomaly_detector")
    if mod is None:
        return 100, "Not checked (module unavailable).", []
    try:
        baseline = mod.load_baseline()
        first_run = baseline["runs"] == 0
        current = mod.sample_processes()
        findings = [] if first_run else mod.detect_anomalies(current, baseline)
        startup_now = mod.snapshot_startup_items()
        if not first_run:
            findings += mod.diff_startup(baseline.get("startup_snapshot"), startup_now)
        baseline = mod.update_process_stats(baseline, current)
        baseline["startup_snapshot"] = startup_now if startup_now is not None else baseline.get("startup_snapshot")
        baseline["runs"] += 1
        mod.save_baseline(baseline)
    except Exception as exc:
        return 70, f"Anomaly check failed: {exc}", []
    if first_run:
        return 100, "Baseline established — run again later to detect deviations.", []
    if not findings:
        return 100, f"No anomalies vs. baseline of {baseline['runs'] - 1} prior run(s).", []
    penalty = {"high": 30, "medium": 15, "low": 5}
    score = max(0, 100 - sum(penalty.get(f[1], 10) for f in findings))
    detail = f"{len(findings)} finding(s): " + "; ".join(f[2] for f in findings[:2])
    fixes = [f[3] for f in findings[:2]]
    return score, detail, fixes


AREAS = [
    ("Storage", check_storage),
    ("Battery", check_battery),
    ("Startup", check_startup),
    ("Security", check_security),
    ("Thermal", check_thermal),
    ("Disk health", check_disk_health),
    ("Performance", check_performance),
    ("Anomaly", check_anomaly),
]


def save_history(overall_score, area_scores):
    os.makedirs(DATA_DIR, exist_ok=True)
    history = []
    if os.path.exists(HISTORY_JSON):
        try:
            with open(HISTORY_JSON) as f:
                history = json.load(f)
        except Exception:
            history = []
    history.append({
        "date": dt.date.today().isoformat(),
        "overall": overall_score,
        "areas": area_scores,
    })
    with open(HISTORY_JSON, "w") as f:
        json.dump(history[-52:], f, indent=2)  # keep ~a year of weekly runs


def render_html_report(out_path):
    """Renders data/score_history.json into a single self-contained HTML
    report — a real weekly report a human can open and glance at, not just
    the JSON history file."""
    history = []
    if os.path.exists(HISTORY_JSON):
        with open(HISTORY_JSON) as f:
            history = json.load(f)
    if not history:
        return None
    latest = history[-1]
    trend = history[-12:]  # last ~12 runs

    def cls(score):
        return "good" if score >= 85 else ("warn" if score >= 60 else "bad")

    rows = "\n".join(
        f'<tr><td>{name}</td><td><span class="badge {cls(score)}">{score}</span></td></tr>'
        for name, score in latest["areas"].items()
    )
    trend_points = ", ".join(f'{{"date":"{h["date"]}","score":{h["overall"]}}}' for h in trend)
    html = f"""<!doctype html>
<title>Laptop Health Report — {latest['date']}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body {{ font-family: system-ui, sans-serif; margin: 2rem; background: #0b0e14; color: #e6e6e6; max-width: 720px; }}
  h1 {{ font-size: 1.4rem; }}
  .score {{ font-size: 3rem; font-weight: 800; }}
  table {{ border-collapse: collapse; width: 100%; margin-top: 1rem; }}
  td {{ padding: .5rem .75rem; border-bottom: 1px solid #2a2f3a; }}
  .badge {{ padding: .15rem .55rem; border-radius: 4px; font-weight: 700; }}
  .good {{ background: #17593a; color: #b7f5ce; }}
  .warn {{ background: #6b551a; color: #ffe6a3; }}
  .bad  {{ background: #6b2323; color: #ffc4c4; }}
  canvas {{ margin-top: 1.5rem; background: #10141d; border-radius: 8px; }}
</style>
<h1>Laptop Health Report — {latest['date']}</h1>
<div class="score">{latest['overall']}<span style="font-size:1.2rem;color:#9aa4b2">/100</span></div>
<table>{rows}</table>
<h2 style="font-size:1rem;margin-top:1.5rem;">Trend (last {len(trend)} runs)</h2>
<canvas id="trend" width="680" height="160"></canvas>
<script>
const points = [{trend_points}];
const c = document.getElementById('trend');
const ctx = c.getContext('2d');
const pad = 20;
const w = c.width - pad * 2, h = c.height - pad * 2;
ctx.strokeStyle = '#4a9eff'; ctx.lineWidth = 2; ctx.beginPath();
points.forEach((p, i) => {{
  const x = pad + (i / Math.max(points.length - 1, 1)) * w;
  const y = pad + h - (p.score / 100) * h;
  i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
}});
ctx.stroke();
ctx.fillStyle = '#9aa4b2'; ctx.font = '11px system-ui';
points.forEach((p, i) => {{
  const x = pad + (i / Math.max(points.length - 1, 1)) * w;
  const y = pad + h - (p.score / 100) * h;
  ctx.fillText(p.score, x - 6, y - 6);
}});
</script>
"""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path


def main():
    ap = argparse.ArgumentParser(description="Laptop Health Dashboard")
    ap.add_argument("--skip", nargs="*", default=[],
                     help="Area names to skip, e.g. --skip Thermal Security")
    ap.add_argument("--html", nargs="?", const=os.path.join(HERE, "report.html"),
                     help="Also write an HTML report (default: report.html) after this run")
    args = ap.parse_args()

    print("Laptop Health Dashboard\n" + "=" * 40)
    results = {}
    all_fixes = []
    for name, fn in AREAS:
        if name in args.skip:
            continue
        print(f"Checking {name}...")
        result = fn()
        if result is None:
            continue  # e.g. no battery on a desktop
        score, detail, fixes = result
        results[name] = (score, detail)
        all_fixes.extend((name, f) for f in fixes)

    if not results:
        print("No checks ran.")
        return

    overall = round(sum(s for s, _ in results.values()) / len(results))

    print(f"\n{'=' * 50}")
    print(f"Overall Health Score: {overall}/100 ({verdict(overall)})")
    print("=" * 50)
    for name, (score, detail) in results.items():
        print(f"{badge(score)} {name:<12} {score:>3}/100  {detail}")

    if all_fixes:
        print("\nTop recommendations:")
        for i, (area, fix) in enumerate(all_fixes[:5], 1):
            print(f"  {i}. [{area}] {fix}")

    save_history(overall, {k: v[0] for k, v in results.items()})
    print(f"\nHistory saved to {HISTORY_JSON} — run weekly to build a trend.")

    if args.html:
        rendered = render_html_report(args.html)
        if rendered:
            print(f"HTML report written to {rendered}")


if __name__ == "__main__":
    main()
