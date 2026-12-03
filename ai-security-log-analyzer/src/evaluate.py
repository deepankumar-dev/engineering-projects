"""Score each rule's precision/recall against the generator's ground truth.

Thresholds in rules_config.py were picked while looking only at the FIRST
half of the timeline; this script reports numbers computed on the SECOND
half only, so the numbers reflect held-out performance, not curve-fitting.
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select

from src.models import Event, get_session
from src.rules import detect_brute_force, detect_credential_stuffing, detect_odd_hour_login

RULE_TO_ATTACK_TYPE = {
    "brute_force": "brute_force",
    "credential_stuffing": "credential_stuffing",
    "odd_hour_login": "odd_hour_login",
}


def load_labels(path: str = "data/labels.json") -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def split_events(events: list) -> tuple[list, list]:
    """Split chronologically at the midpoint timestamp."""
    events = sorted(events, key=lambda e: e.timestamp)
    mid = len(events) // 2
    mid_time = events[mid].timestamp
    first_half = [e for e in events if e.timestamp < mid_time]
    second_half = [e for e in events if e.timestamp >= mid_time]
    return first_half, second_half


def score_rule(hits, attack_type: str, labels: dict, second_half_ips: set[str]) -> dict:
    detected_ips = {h.source_ip for h in hits}
    ground_truth_ips = {
        ip for ip, atype in labels["attackers"].items() if atype == attack_type and ip in second_half_ips
    }

    true_positives = detected_ips & ground_truth_ips
    false_positives = detected_ips - ground_truth_ips
    false_negatives = ground_truth_ips - detected_ips

    precision = len(true_positives) / len(detected_ips) if detected_ips else float("nan")
    recall = len(true_positives) / len(ground_truth_ips) if ground_truth_ips else float("nan")

    return {
        "rule": attack_type,
        "detected_ips": sorted(detected_ips),
        "ground_truth_ips": sorted(ground_truth_ips),
        "true_positives": len(true_positives),
        "false_positives": len(false_positives),
        "false_negatives": len(false_negatives),
        "precision": precision,
        "recall": recall,
    }


def main(db_path: str = "data/logs.db", labels_path: str = "data/labels.json"):
    session = get_session(db_path)
    events = list(session.execute(select(Event)).scalars())
    session.close()

    if not events:
        print("No events in database. Run: python -m src.parser data/auth.log")
        return

    labels = load_labels(labels_path)
    _, second_half = split_events(events)
    second_half_ips = {e.source_ip for e in second_half}

    results = [
        score_rule(detect_brute_force(second_half), "brute_force", labels, second_half_ips),
        score_rule(detect_credential_stuffing(second_half), "credential_stuffing", labels, second_half_ips),
        score_rule(detect_odd_hour_login(second_half), "odd_hour_login", labels, second_half_ips),
    ]

    print(f"\nEvaluated on {len(second_half)} held-out events ({len(second_half_ips)} distinct IPs)\n")
    print(f"{'Rule':<22}{'Precision':<12}{'Recall':<12}{'TP':<5}{'FP':<5}{'FN':<5}")
    print("-" * 60)
    for r in results:
        p = f"{r['precision']:.2f}" if r["precision"] == r["precision"] else "n/a"
        rc = f"{r['recall']:.2f}" if r["recall"] == r["recall"] else "n/a"
        print(f"{r['rule']:<22}{p:<12}{rc:<12}{r['true_positives']:<5}{r['false_positives']:<5}{r['false_negatives']:<5}")

    Path("data").mkdir(exist_ok=True)
    with open("data/evaluation_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)
    print("\nWrote data/evaluation_results.json")


if __name__ == "__main__":
    main()
