"""#57 CRM for small businesses: a lead pipeline with stage tracking and
follow-up nudges for leads that have gone quiet."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

STAGES = ["new", "contacted", "qualified", "proposal_sent", "won", "lost"]


@dataclass
class Lead:
    name: str
    stage: str = "new"
    last_contacted: date = field(default_factory=date.today)
    value: float = 0.0

    def advance(self, new_stage: str) -> None:
        if new_stage not in STAGES:
            raise ValueError(f"Unknown stage {new_stage!r}")
        self.stage = new_stage
        self.last_contacted = date.today()


def pipeline_summary(leads: list[Lead]) -> dict:
    by_stage: dict[str, dict] = {}
    for stage in STAGES:
        stage_leads = [l for l in leads if l.stage == stage]
        by_stage[stage] = {"count": len(stage_leads), "value": round(sum(l.value for l in stage_leads), 2)}
    return by_stage


def leads_needing_followup(leads: list[Lead], stale_after_days: int = 5) -> list[Lead]:
    cutoff = date.today() - timedelta(days=stale_after_days)
    return [l for l in leads if l.stage not in ("won", "lost") and l.last_contacted <= cutoff]
