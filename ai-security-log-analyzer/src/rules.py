"""Deterministic detection rules: brute force, credential stuffing, odd-hour login.

Each rule takes the full list of events for one IP (already sorted by time)
and returns zero or more (window_start, window_end, evidence_event_ids)
tuples. Repeated firings for the same IP+rule within a window are grouped
into a single alert (one incident) rather than one alert per matching line.

Detection here is deterministic on purpose: the LLM only explains an alert
after the fact, it never decides whether one fires.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

from src.rules_config import BRUTE_FORCE, CREDENTIAL_STUFFING, ODD_HOUR_LOGIN


@dataclass
class RuleHit:
    rule_name: str
    source_ip: str
    window_start: object
    window_end: object
    evidence_event_ids: list[int]
    severity: str
    detail: str


def _events_by_ip(events: list) -> dict[str, list]:
    by_ip = defaultdict(list)
    for e in events:
        by_ip[e.source_ip].append(e)
    for ip in by_ip:
        by_ip[ip].sort(key=lambda e: e.timestamp)
    return by_ip


def detect_brute_force(events: list, cfg: dict = BRUTE_FORCE) -> list[RuleHit]:
    """Many failed attempts against the SAME username from one IP in a short window."""
    hits = []
    window = timedelta(minutes=cfg["window_minutes"])
    by_ip = _events_by_ip(events)

    for ip, ip_events in by_ip.items():
        failures = [e for e in ip_events if not e.success]
        by_user = defaultdict(list)
        for e in failures:
            by_user[e.username].append(e)

        for user, user_events in by_user.items():
            i = 0
            n = len(user_events)
            while i < n:
                j = i
                while j < n and user_events[j].timestamp - user_events[i].timestamp <= window:
                    j += 1
                cluster = user_events[i:j]
                if len(cluster) >= cfg["min_failures"]:
                    hits.append(
                        RuleHit(
                            rule_name="brute_force",
                            source_ip=ip,
                            window_start=cluster[0].timestamp,
                            window_end=cluster[-1].timestamp,
                            evidence_event_ids=[e.id for e in cluster],
                            severity=cfg["severity"],
                            detail=f"{len(cluster)} failed logins for user '{user}' from {ip}",
                        )
                    )
                    i = j  # don't re-alert on the same cluster
                else:
                    i += 1
    return hits


def detect_credential_stuffing(events: list, cfg: dict = CREDENTIAL_STUFFING) -> list[RuleHit]:
    """One IP tries many DIFFERENT usernames, few attempts each — a stuffing pattern."""
    hits = []
    window = timedelta(minutes=cfg["window_minutes"])
    by_ip = _events_by_ip(events)

    for ip, ip_events in by_ip.items():
        failures = [e for e in ip_events if not e.success]
        i = 0
        n = len(failures)
        while i < n:
            j = i
            while j < n and failures[j].timestamp - failures[i].timestamp <= window:
                j += 1
            cluster = failures[i:j]
            users = defaultdict(int)
            for e in cluster:
                users[e.username] += 1

            max_per_user = max(users.values()) if users else 0
            if len(users) >= cfg["min_distinct_users"] and max_per_user <= cfg["max_attempts_per_user"]:
                hits.append(
                    RuleHit(
                        rule_name="credential_stuffing",
                        source_ip=ip,
                        window_start=cluster[0].timestamp,
                        window_end=cluster[-1].timestamp,
                        evidence_event_ids=[e.id for e in cluster],
                        severity=cfg["severity"],
                        detail=f"{len(users)} distinct usernames tried from {ip} in {cfg['window_minutes']}m",
                    )
                )
                i = j
            else:
                i += 1
    return hits


def detect_odd_hour_login(events: list, cfg: dict = ODD_HOUR_LOGIN) -> list[RuleHit]:
    """A successful login landing inside the configured odd-hour window."""
    hits = []
    for e in events:
        if e.success and cfg["start_hour"] <= e.timestamp.hour < cfg["end_hour"]:
            hits.append(
                RuleHit(
                    rule_name="odd_hour_login",
                    source_ip=e.source_ip,
                    window_start=e.timestamp,
                    window_end=e.timestamp,
                    evidence_event_ids=[e.id],
                    severity=cfg["severity"],
                    detail=f"Successful login for '{e.username}' at {e.timestamp.strftime('%H:%M')} from {e.source_ip}",
                )
            )
    return hits


ALL_RULES = [detect_brute_force, detect_credential_stuffing, detect_odd_hour_login]


def run_all_rules(events: list) -> list[RuleHit]:
    hits: list[RuleHit] = []
    for rule_fn in ALL_RULES:
        hits.extend(rule_fn(events))
    return hits
