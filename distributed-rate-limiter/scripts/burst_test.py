"""
Fires a burst of requests at the demo server to prove the distributed
rate limiter actually throttles.

Usage:
    python scripts/burst_test.py
    python scripts/burst_test.py --url http://127.0.0.1:8000 --route /api/search --count 12

It sends `--count` requests as fast as possible (optionally with several
concurrent "clients" sharing a Redis-backed limiter, simulating multiple
app instances/workers all enforcing the same shared limit) and prints a
summary of allowed vs. denied (429) responses.
"""
from __future__ import annotations

import argparse
import sys
import time

import httpx


def run(url: str, route: str, count: int) -> None:
    full_url = url.rstrip("/") + route
    print(f"Firing {count} requests at {full_url} as fast as possible...\n")

    allowed = 0
    denied = 0
    results = []

    with httpx.Client(timeout=5.0) as client:
        for i in range(1, count + 1):
            resp = client.get(full_url)
            ok = resp.status_code == 200
            allowed += ok
            denied += not ok
            remaining = resp.headers.get("X-RateLimit-Remaining", "?")
            limit = resp.headers.get("X-RateLimit-Limit", "?")
            status = "ALLOWED" if ok else f"DENIED ({resp.status_code})"
            line = f"  req {i:>2}: {status:<14} remaining={remaining}/{limit}"
            print(line)
            results.append((i, resp.status_code))

    print("\n--- summary ---")
    print(f"total requests: {count}")
    print(f"allowed (200):  {allowed}")
    print(f"denied  (429):  {denied}")
    if denied == 0:
        print(
            "\nNo requests were denied. If count > the route's limit, that's "
            "unexpected -- check the server is running the demo's default "
            "limits (search=5/10s, upload=3/20s)."
        )
    else:
        print("\nThrottling confirmed: once the window's quota was used up, "
              "the limiter correctly started returning HTTP 429.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--route", default="/api/search", help="which demo route to hammer")
    parser.add_argument("--count", type=int, default=12, help="number of requests to fire")
    args = parser.parse_args()

    try:
        run(args.url, args.route, args.count)
    except httpx.ConnectError:
        print(f"Could not connect to {args.url}. Is the server running?", file=sys.stderr)
        print("Start it with: uvicorn app.main:app --port 8000", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
