"""
Example: using the feature_flag_client SDK against a running feature-flag-service.

Run the service first (from the project root):
    uvicorn app.main:app --reload

Then run this script:
    python examples/example_usage.py

This creates a flag "example_flag" at 50% rollout (if it doesn't exist yet),
then evaluates it for 20 different user_ids to demonstrate:
  1. Roughly half of users get True / half get False (percentage rollout works).
  2. The SAME user_id always gets the SAME result across repeated calls
     (consistent hashing works).
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sdk"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import requests
from feature_flag_client import FeatureFlagClient

BASE_URL = os.environ.get("FEATURE_FLAG_SERVICE_URL", "http://127.0.0.1:8000")
FLAG_NAME = "example_flag"


def ensure_flag_exists():
    resp = requests.get(f"{BASE_URL}/api/flags/{FLAG_NAME}")
    if resp.status_code == 200:
        print(f"Flag '{FLAG_NAME}' already exists, updating to 50% rollout / enabled.")
        requests.put(f"{BASE_URL}/api/flags/{FLAG_NAME}",
                     json={"enabled": True, "rollout_percentage": 50})
        return
    print(f"Creating flag '{FLAG_NAME}' at 50% rollout...")
    resp = requests.post(f"{BASE_URL}/api/flags", json={
        "name": FLAG_NAME,
        "description": "Example flag created by example_usage.py",
        "enabled": True,
        "rollout_percentage": 50,
    })
    resp.raise_for_status()


def main():
    ensure_flag_exists()

    print(f"\nInitializing SDK client against {BASE_URL} (poll_interval=5s)...")
    client = FeatureFlagClient(base_url=BASE_URL, poll_interval=5)

    user_ids = [f"user-{i}" for i in range(1, 21)]

    print(f"\nEvaluating '{FLAG_NAME}' for {len(user_ids)} users (50% rollout):\n")
    results = {}
    for uid in user_ids:
        enabled = client.is_enabled(FLAG_NAME, user_id=uid)
        results[uid] = enabled
        print(f"  {uid:10s} -> {'ENABLED ' if enabled else 'disabled'}")

    enabled_count = sum(1 for v in results.values() if v)
    print(f"\n{enabled_count}/{len(user_ids)} users enabled "
          f"(~{enabled_count / len(user_ids) * 100:.0f}%, expect roughly 50%)")

    print("\nRe-evaluating the SAME users 3 more times to prove determinism...")
    stable = True
    for trial in range(3):
        for uid in user_ids:
            again = client.is_enabled(FLAG_NAME, user_id=uid)
            if again != results[uid]:
                stable = False
                print(f"  MISMATCH for {uid}: first={results[uid]} now={again}")
    print("Deterministic per-user results across repeated calls: "
          f"{'YES' if stable else 'NO -- BUG'}")

    client.stop()


if __name__ == "__main__":
    main()
