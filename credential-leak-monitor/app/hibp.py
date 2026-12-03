"""Optional integration with the real Have I Been Pwned (HIBP) public API.

Scope note: HIBP's account-level breach-check endpoint
(GET /breachedaccount/{email}) requires a paid API key (sent via the
'hibp-api-key' header). Its domain-search endpoint likewise requires a
verified/subscribed domain. Without a key, this module still lets us verify
plain internet reachability to the HIBP host, and it exposes a
best-effort account-check function that simply reports "no key configured"
when HIBP_API_KEY is not set, rather than failing the whole app.

This module NEVER scrapes HIBP's website or any other site — it only calls
the documented public REST API at https://haveibeenpwned.com/api/v3.
"""
import os
import requests

HIBP_BASE_URL = "https://haveibeenpwned.com/api/v3"
USER_AGENT = "credential-leak-monitor-demo/1.0 (+https://github.com/example/credential-leak-monitor)"


def check_internet_access(timeout=3):
    """Quick, short-timeout reachability check against the HIBP host.

    Returns a dict describing whether we could reach the HIBP API at all,
    without requiring an API key. Any exception (DNS failure, timeout,
    proxy block, offline sandbox, etc.) is treated as "no internet access"
    and reported back rather than raised.
    """
    try:
        with requests.get(
            f"{HIBP_BASE_URL}/breaches",
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            stream=True,
        ) as response:
            status_code = response.status_code
        return {
            "reachable": True,
            "status_code": status_code,
            "note": "Successfully reached HIBP public API (/breaches endpoint, no key required).",
        }
    except requests.exceptions.RequestException as exc:
        return {
            "reachable": False,
            "status_code": None,
            "note": f"Could not reach HIBP API: {exc.__class__.__name__}: {exc}",
        }


def get_api_key():
    return os.environ.get("HIBP_API_KEY", "").strip()


def check_account(email, timeout=5):
    """Check a single email against the real HIBP account-breach endpoint.

    Requires HIBP_API_KEY to be set in the environment (paid subscription).
    If no key is configured, returns a status explaining that instead of
    calling the API (the account-level endpoint always 401s without a key).
    """
    api_key = get_api_key()
    if not api_key:
        return {
            "checked": False,
            "reason": "no_api_key_configured",
            "breaches": [],
        }

    try:
        resp = requests.get(
            f"{HIBP_BASE_URL}/breachedaccount/{email}",
            headers={
                "hibp-api-key": api_key,
                "User-Agent": USER_AGENT,
            },
            params={"truncateResponse": "false"},
            timeout=timeout,
        )
    except requests.exceptions.RequestException as exc:
        return {
            "checked": False,
            "reason": f"request_failed: {exc}",
            "breaches": [],
        }

    if resp.status_code == 200:
        return {"checked": True, "reason": "ok", "breaches": resp.json()}
    if resp.status_code == 404:
        return {"checked": True, "reason": "ok", "breaches": []}
    return {
        "checked": False,
        "reason": f"hibp_status_{resp.status_code}",
        "breaches": [],
    }
