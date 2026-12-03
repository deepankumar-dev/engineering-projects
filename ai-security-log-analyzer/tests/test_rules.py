from datetime import datetime, timedelta
from types import SimpleNamespace

from src.rules import detect_brute_force, detect_credential_stuffing, detect_odd_hour_login

BASE = datetime(2026, 9, 1, 10, 0, 0)


def make_event(i, ts, ip, user, success):
    return SimpleNamespace(id=i, timestamp=ts, source_ip=ip, username=user, success=success)


def test_brute_force_fires_on_burst():
    events = [
        make_event(i, BASE + timedelta(seconds=i * 2), "203.0.113.5", "root", False) for i in range(10)
    ]
    hits = detect_brute_force(events)
    assert len(hits) == 1
    assert hits[0].rule_name == "brute_force"
    assert hits[0].source_ip == "203.0.113.5"


def test_brute_force_silent_on_normal_traffic():
    events = [
        make_event(i, BASE + timedelta(minutes=i * 10), "10.0.1.5", "deploy", True) for i in range(5)
    ]
    assert detect_brute_force(events) == []


def test_credential_stuffing_fires_on_many_distinct_users():
    events = [
        make_event(i, BASE + timedelta(seconds=i * 3), "185.220.101.9", f"user{i}", False) for i in range(8)
    ]
    hits = detect_credential_stuffing(events)
    assert len(hits) == 1
    assert hits[0].rule_name == "credential_stuffing"


def test_credential_stuffing_silent_when_same_user_repeated():
    # same user repeatedly -> should be caught by brute force, not credential stuffing
    events = [
        make_event(i, BASE + timedelta(seconds=i * 2), "203.0.113.5", "root", False) for i in range(10)
    ]
    assert detect_credential_stuffing(events) == []


def test_odd_hour_login_fires_at_3am():
    events = [make_event(1, BASE.replace(hour=3), "10.0.2.14", "alice", True)]
    hits = detect_odd_hour_login(events)
    assert len(hits) == 1
    assert hits[0].rule_name == "odd_hour_login"


def test_odd_hour_login_silent_during_business_hours():
    events = [make_event(1, BASE.replace(hour=14), "10.0.2.14", "alice", True)]
    assert detect_odd_hour_login(events) == []
