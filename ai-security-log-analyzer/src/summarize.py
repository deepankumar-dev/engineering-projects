"""Fill in summary/recommended_action for any Alert rows that don't have one yet."""
from __future__ import annotations

import json

from sqlalchemy import select

from src.llm_explainer import explain_alert
from src.models import Alert, Event, get_session


def run(db_path: str = "data/logs.db"):
    session = get_session(db_path)
    alerts = list(session.execute(select(Alert).where(Alert.summary.is_(None))).scalars())

    updated = 0
    for alert in alerts:
        event_ids = json.loads(alert.evidence_event_ids)
        events = (
            list(session.execute(select(Event).where(Event.id.in_(event_ids))).scalars())
            if event_ids
            else []
        )
        evidence_lines = [e.raw_line for e in events[:5]]
        result = explain_alert(alert, evidence_lines)
        alert.summary = result["summary"]
        alert.recommended_action = result["recommended_action"]
        updated += 1

    session.commit()
    session.close()
    return {"alerts_summarized": updated}


if __name__ == "__main__":
    print(run())
