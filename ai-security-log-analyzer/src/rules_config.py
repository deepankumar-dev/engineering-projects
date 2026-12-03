"""Thresholds for the rule engine, tuned on the first half of the demo data.

Kept as plain Python (not YAML) so there is one less file format to parse for
a one-day build; swap for a config file loader later without touching rules.py.
"""

BRUTE_FORCE = {
    "window_minutes": 5,
    "min_failures": 8,       # failed attempts from one IP against one user in the window
    "severity": "high",
}

CREDENTIAL_STUFFING = {
    "window_minutes": 10,
    "min_distinct_users": 6,  # distinct usernames tried by one IP in the window
    "max_attempts_per_user": 2,  # low attempts-per-user distinguishes this from brute force
    "severity": "high",
}

ODD_HOUR_LOGIN = {
    "start_hour": 0,   # inclusive
    "end_hour": 5,     # exclusive — 00:00-04:59 counts as odd-hour
    "severity": "medium",
}
