"""
Battery Health Predictor
Reads Windows battery capacity history (via `powercfg /batteryreport`) or, if
unavailable, samples the live WMI battery data, appends it to a local history
file, then fits a linear regression on capacity-fade over time to forecast
when the battery will drop below 60% of its design capacity (a common
"needs replacement" threshold) and gives charging-habit tips.
"""
import csv
import datetime as dt
import os
import platform
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np

# Prevents the spawned powercfg subprocess from attaching a visible console
# window. Without this, running under Task Scheduler (no interactive
# desktop session, as the README recommends for this tool) can cause a
# console control event to propagate and kill this whole process with
# STATUS_CONTROL_C_EXIT — it would then silently fail every scheduled run
# despite working fine interactively.
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
from sklearn.linear_model import LinearRegression

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")
HISTORY_CSV = os.path.join(DATA_DIR, "capacity_history.csv")
REPORT_XML = os.path.join(DATA_DIR, "battery-report.xml")
REPLACEMENT_THRESHOLD = 0.60  # replace battery once health drops below this


def generate_powercfg_report():
    """Ask Windows to generate an XML battery report; returns True on success."""
    try:
        subprocess.run(
            ["powercfg", "/batteryreport", "/xml", "/output", REPORT_XML],
            check=True, capture_output=True, timeout=30, creationflags=_NO_WINDOW,
        )
        return os.path.exists(REPORT_XML)
    except Exception:
        return False


def parse_powercfg_report():
    """Extract (date, design_capacity, full_charge_capacity) rows from the report.

    Windows versions since ~2020 no longer populate <CapacityHistory> in the
    XML report (privacy change) — most machines will only ever have today's
    single DesignCapacity/FullChargeCapacity reading. We still record that as
    a one-row history entry so a trend can build up across repeated runs,
    rather than silently reporting "unavailable" forever.
    """
    rows = []
    if not os.path.exists(REPORT_XML):
        return rows
    ns = {"a": "http://schemas.microsoft.com/battery/2012"}
    try:
        tree = ET.parse(REPORT_XML)
        root = tree.getroot()
        design_cap = None
        full_charge_cap = None
        for battery in root.iter("{http://schemas.microsoft.com/battery/2012}Battery"):
            dc = battery.find("a:DesignCapacity", ns)
            if dc is not None:
                design_cap = int(dc.text)
            fcc_el = battery.find("a:FullChargeCapacity", ns)
            if fcc_el is not None:
                full_charge_cap = int(fcc_el.text)
        if design_cap is None:
            return rows
        history = root.find(".//a:CapacityHistory", ns)
        if history is not None:
            for entry in history.findall("a:CapacityHistoryEntry", ns):
                date_txt = entry.get("Period") or entry.findtext("a:Period", default="", namespaces=ns)
                fcc = entry.get("FullChargeCapacity") or entry.findtext("a:FullChargeCapacity", namespaces=ns)
                if not date_txt or not fcc:
                    continue
                try:
                    fcc = int(fcc)
                except ValueError:
                    continue
                rows.append((date_txt[:7], design_cap, fcc))  # YYYY-MM granularity
        if not rows and full_charge_cap is not None:
            rows.append((dt.date.today().isoformat(), design_cap, full_charge_cap))
    except Exception:
        pass
    return rows


def sample_live_battery():
    """Fallback: sample psutil battery percent as a coarse capacity proxy."""
    try:
        import psutil
        batt = psutil.sensors_battery()
        if batt is None:
            return None
        return dt.date.today().isoformat(), 100, int(batt.percent)
    except Exception:
        return None


def load_history():
    if not os.path.exists(HISTORY_CSV):
        return []
    with open(HISTORY_CSV, newline="") as f:
        return [(r[0], int(r[1]), int(r[2])) for r in csv.reader(f) if r]


def save_history(rows):
    os.makedirs(DATA_DIR, exist_ok=True)
    seen = {}
    for date, design, fcc in rows:
        seen[date] = (design, fcc)  # de-dupe by date, keep latest
    with open(HISTORY_CSV, "w", newline="") as f:
        w = csv.writer(f)
        for date, (design, fcc) in sorted(seen.items()):
            w.writerow([date, design, fcc])


def forecast_replacement(rows):
    """Fit health% vs. day-index with linear regression; predict crossing date."""
    if len(rows) < 2:
        return None
    dates, design_caps, fccs = zip(*rows)
    day0 = None
    xs, ys = [], []
    for date_str, design, fcc in rows:
        try:
            d = dt.datetime.strptime(date_str, "%Y-%m-%d") if len(date_str) == 10 \
                else dt.datetime.strptime(date_str + "-01", "%Y-%m-%d")
        except ValueError:
            continue
        if day0 is None:
            day0 = d
        xs.append((d - day0).days)
        ys.append(fcc / design)
    if len(xs) < 2:
        return None
    X = np.array(xs).reshape(-1, 1)
    y = np.array(ys)
    model = LinearRegression().fit(X, y)
    slope = model.coef_[0]
    if slope >= 0:
        return {"trend": "stable_or_improving", "current_health": round(ys[-1] * 100, 1)}
    days_to_threshold = (REPLACEMENT_THRESHOLD - model.intercept_) / slope
    replace_date = day0 + dt.timedelta(days=max(days_to_threshold, 0))
    return {
        "trend": "declining",
        "current_health": round(ys[-1] * 100, 1),
        "fade_per_year_pct": round(-slope * 365 * 100, 2),
        "estimated_replacement_date": replace_date.date().isoformat(),
    }


def charging_tips(current_health):
    tips = [
        "Keep charge between 20% and 80% for daily use; avoid sitting at 100% for long periods.",
        "Avoid deep-discharging to 0% regularly — partial cycles are gentler on lithium-ion cells.",
        "Unplug once fully charged rather than leaving it on AC power for many hours.",
        "Avoid charging in high-heat environments; heat accelerates capacity fade more than cycling does.",
    ]
    if current_health is not None and current_health < 80:
        tips.insert(0, "Health is already below 80% — consider enabling Windows' battery limit / "
                       "manufacturer charge-limiter (e.g. Lenovo Vantage, Dell Power Manager) at ~80%.")
    return tips


def main():
    print("Battery Health Predictor\n" + "=" * 40)
    report_ok = generate_powercfg_report()
    rows = parse_powercfg_report() if report_ok else []
    if rows:
        print(f"Parsed {len(rows)} capacity entries from powercfg report "
              f"(design vs. full-charge capacity — true wear, not just charge %).")
    elif report_ok:
        print("powercfg report generated but had no usable capacity data — "
              "sampling live battery percentage instead.")
    else:
        print("powercfg battery report unavailable — sampling live battery percentage instead.")
        live = sample_live_battery()
        if live:
            rows = [live]
        else:
            print("No battery detected on this device (desktop, or battery API unavailable).")
            sys.exit(1)

    history = load_history() + rows
    save_history(history)
    history = load_history()

    forecast = forecast_replacement(history)
    if forecast is None:
        latest_design, latest_fcc = history[-1][1], history[-1][2]
        print(f"\nCurrent health: {round(latest_fcc / latest_design * 100, 1)}% "
              f"({latest_fcc} mWh full charge / {latest_design} mWh design capacity)")
        print("Not enough historical data yet to forecast a fade trend (needs 2+ readings).")
        print("Run this tool again periodically (e.g. weekly, via Task Scheduler) to build history.")
    elif forecast["trend"] == "stable_or_improving":
        print(f"\nCurrent health: {forecast['current_health']}% — capacity trend is flat/improving.")
    else:
        print(f"\nCurrent health: {forecast['current_health']}%")
        print(f"Fade rate: ~{forecast['fade_per_year_pct']}% per year")
        print(f"Estimated replacement needed by: {forecast['estimated_replacement_date']}")

    print("\nCharging habit suggestions:")
    for tip in charging_tips(forecast.get("current_health") if forecast else None):
        print(f"  - {tip}")


if __name__ == "__main__":
    main()
