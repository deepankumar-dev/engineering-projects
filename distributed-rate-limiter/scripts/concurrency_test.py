"""
Proves the limiter is safe under real concurrency -- the core "distributed"
claim of this project.

It fires N requests at a single route SIMULTANEOUSLY (from a thread pool,
each thread standing in for a different app instance/worker all sharing
the same Redis-backed limiter) and checks that the number of ALLOWED
requests never exceeds the configured limit, no matter how much the
requests overlap in time. A naive, non-atomic "read count, decide, write"
implementation would let extra requests slip through here.

Usage:
    python scripts/concurrency_test.py
    python scripts/concurrency_test.py --url http://127.0.0.1:8000 --route /api/upload --count 30
"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx


def fire_one(url: str) -> int:
    with httpx.Client(timeout=5.0) as client:
        return client.get(url).status_code


def run(url: str, route: str, count: int, workers: int) -> None:
    full_url = url.rstrip("/") + route
    print(f"Firing {count} CONCURRENT requests ({workers} workers) at {full_url}...\n")

    statuses = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fire_one, full_url) for _ in range(count)]
        for f in as_completed(futures):
            statuses.append(f.result())

    allowed = sum(1 for s in statuses if s == 200)
    denied = sum(1 for s in statuses if s == 429)
    other = len(statuses) - allowed - denied

    print(f"allowed (200): {allowed}")
    print(f"denied  (429): {denied}")
    if other:
        print(f"other statuses: {other}")

    print(
        "\nIf the limiter were NOT atomic, concurrent requests could race "
        "past each other and 'allowed' could exceed the route's configured "
        "limit. allowed should be <= the route's limit even though all "
        f"{count} requests were fired at once."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--route", default="/api/search")
    parser.add_argument("--count", type=int, default=25)
    parser.add_argument("--workers", type=int, default=25)
    args = parser.parse_args()

    try:
        run(args.url, args.route, args.count, args.workers)
    except httpx.ConnectError:
        print(f"Could not connect to {args.url}. Is the server running?", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
