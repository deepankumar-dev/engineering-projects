"""Run the rule engine (and optionally the ML detector) over ingested events
and persist results as Alert rows, skipping alerts already stored for the
same rule+IP+window so re-running detection is idempotent.
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models import Alert, Event, get_session
from src.rules import RuleHit, run_all_rules


def _alert_exists(session: Session, hit: RuleHit) -> bool:
    existing = session.execute(
        select(Alert.id).where(
            Alert.rule_name == hit.rule_name,
            Alert.source_ip == hit.source_ip,
            Alert.window_start == hit.window_start,
        )
    ).first()
    return existing is not None


def persist_hits(session: Session, hits: list[RuleHit]) -> int:
    written = 0
    for hit in hits:
        if _alert_exists(session, hit):
            continue
        alert = Alert(
            rule_name=hit.rule_name,
            source_ip=hit.source_ip,
            window_start=hit.window_start,
            window_end=hit.window_end,
            severity=hit.severity,
            evidence_event_ids=json.dumps(hit.evidence_event_ids),
            summary=None,
            recommended_action=None,
        )
        session.add(alert)
        written += 1
    session.commit()
    return written


def run_detection(db_path: str = "data/logs.db", include_ml: bool = True) -> dict:
    session = get_session(db_path)
    events = list(session.execute(select(Event)).scalars())

    rule_hits = run_all_rules(events)
    written = persist_hits(session, rule_hits)

    ml_written = 0
    if include_ml:
        from src.ml_detector import detect_ml_anomalies

        ml_hits = detect_ml_anomalies(events)
        ml_written = persist_hits(session, ml_hits)

    session.close()
    return {
        "events_scanned": len(events),
        "rule_alerts_written": written,
        "ml_alerts_written": ml_written,
    }


if __name__ == "__main__":
    result = run_detection()
    print(result)
