"""
Fleet Health Monitor — Agent
Runs the same health checks as laptop-health-dashboard (reused directly, not
re-implemented) and POSTs the result to a central Fleet Health Monitor
server, so an admin can see disk space, battery wear, security gaps, etc.
across every machine in one place.

Config via environment variables or flags:
  FLEET_SERVER_URL   e.g. http://fleet.example.local:5000
  FLEET_API_KEY      shared bearer token configured on the server
"""
import argparse
import importlib.util
import os
import socket
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_PATH = os.path.join(HERE, "..", "..", "laptop-health-dashboard", "dashboard.py")


def load_dashboard():
    if not os.path.exists(DASHBOARD_PATH):
        raise FileNotFoundError(
            f"laptop-health-dashboard not found at {DASHBOARD_PATH} — the agent "
            "reuses its checks rather than duplicating them, so that sibling "
            "project must be present."
        )
    spec = importlib.util.spec_from_file_location("dashboard", DASHBOARD_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def collect_report(dashboard):
    results = {}
    for name, fn in dashboard.AREAS:
        try:
            r = fn()
        except Exception as exc:
            r = (50, f"check failed: {exc}", [])
        if r is None:
            continue  # e.g. no battery on a desktop
        score, detail, fixes = r
        results[name] = {"score": score, "detail": detail, "fixes": fixes}
    overall = round(sum(v["score"] for v in results.values()) / len(results)) if results else None
    return {
        "hostname": socket.gethostname(),
        "timestamp": time.time(),
        "overall_score": overall,
        "areas": results,
    }


def send_report(report, server_url, api_key):
    resp = requests.post(
        f"{server_url.rstrip('/')}/api/report",
        json=report,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def main():
    ap = argparse.ArgumentParser(description="Fleet Health Monitor Agent")
    ap.add_argument("--server", default=os.environ.get("FLEET_SERVER_URL", "http://localhost:5000"),
                     help="Fleet server base URL (or set FLEET_SERVER_URL)")
    ap.add_argument("--api-key", default=os.environ.get("FLEET_API_KEY", ""),
                     help="Shared bearer token (or set FLEET_API_KEY)")
    args = ap.parse_args()

    print("Fleet Health Monitor Agent\n" + "=" * 40)
    if not args.api_key:
        print("No API key set — pass --api-key or set FLEET_API_KEY. Aborting.")
        return 1

    dashboard = load_dashboard()
    print("Collecting health metrics...")
    report = collect_report(dashboard)
    print(f"Overall score: {report['overall_score']}/100 for '{report['hostname']}'")
    for name, area in report["areas"].items():
        print(f"  {name}: {area['score']}/100 — {area['detail']}")

    try:
        result = send_report(report, args.server, args.api_key)
        print(f"\nReported to {args.server}: {result}")
    except requests.exceptions.RequestException as exc:
        print(f"\nFailed to reach server at {args.server}: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
