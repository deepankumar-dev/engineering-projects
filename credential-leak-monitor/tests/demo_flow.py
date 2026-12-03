"""End-to-end demo/smoke script exercising the full flow described in the
README: register watched identities (one exposed, one clean), confirm
detection, inject a new synthetic breach, and confirm the previously-clean
identity is now flagged as a NEW exposure on re-check.

Usage:
    python data/seed_breaches.py --reset
    python run.py                 # in one terminal (defaults to port 5000)
    python tests/demo_flow.py     # in another terminal

Set BASE_URL env var if you started the server on a non-default port, e.g.:
    BASE_URL=http://127.0.0.1:5057 python tests/demo_flow.py
"""
import os
import sys
import json
import requests

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000")

KNOWN_EXPOSED_EMAIL = "priya.patel@examplecorp-demo.com"
CLEAN_EMAIL = "freshclean.demo.user@examplecorp-demo.com"


def _assert(cond, msg):
    if not cond:
        print(f"FAIL: {msg}")
        sys.exit(1)
    print(f"OK: {msg}")


def main():
    print(f"Using BASE_URL={BASE_URL}")

    r = requests.get(f"{BASE_URL}/api/hibp-status", timeout=5)
    print("HIBP status:", r.json())

    r = requests.post(
        f"{BASE_URL}/api/watch",
        json={
            "domain": "examplecorp-demo.com",
            "emails": [KNOWN_EXPOSED_EMAIL, CLEAN_EMAIL],
        },
        timeout=5,
    )
    _assert(r.status_code == 201, "POST /api/watch returns 201")
    body = r.json()

    by_identity = {row["identity"]: row for row in body["initial_check"]}
    _assert(by_identity[KNOWN_EXPOSED_EMAIL]["exposed"] is True,
            f"{KNOWN_EXPOSED_EMAIL} correctly reported as EXPOSED")
    _assert(by_identity[CLEAN_EMAIL]["exposed"] is False,
            f"{CLEAN_EMAIL} correctly reported as clean")

    r = requests.post(
        f"{BASE_URL}/api/admin/add-breach",
        json={
            "name": "NewFakeService2024Leak-smoketest",
            "breach_date": "2024-05-01",
            "description": "Injected during automated demo run.",
            "records": [
                {
                    "email": CLEAN_EMAIL,
                    "username": "freshclean",
                    "password_hash": "sha256$smoketestfakehash",
                    "leaked_fields": ["email", "username", "password_hash"],
                }
            ],
        },
        timeout=5,
    )
    _assert(r.status_code == 201, "POST /api/admin/add-breach returns 201 (new synthetic breach added)")

    r = requests.post(f"{BASE_URL}/api/check", timeout=5)
    _assert(r.status_code == 200, "POST /api/check returns 200")
    report = r.json()
    new_identities = {e["identity"] for e in report["new_exposures"]}
    _assert(CLEAN_EMAIL in new_identities,
            f"{CLEAN_EMAIL} now flagged as a NEW exposure after breach injection")

    # Re-check again: should NOT re-flag the same exposure.
    r = requests.post(f"{BASE_URL}/api/check", timeout=5)
    report2 = r.json()
    new_identities2 = {e["identity"] for e in report2["new_exposures"]}
    _assert(CLEAN_EMAIL not in new_identities2,
            "Re-check does not re-flag an already-known exposure (no duplicate alert)")

    print("\nAll demo flow checks passed.")


if __name__ == "__main__":
    main()
