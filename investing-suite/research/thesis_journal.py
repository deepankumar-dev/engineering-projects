"""#40 Investment thesis journal: logs why you bought and reminds you to
review quarterly. #41 Bias detector: scans your own notes for confirmation-bias
and overconfidence language patterns — both operate on the same journal entries."""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta

OVERCONFIDENCE_PHRASES = ["definitely will", "guaranteed", "can't lose", "no risk", "sure thing", "always goes up"]
CONFIRMATION_BIAS_PHRASES = ["ignoring the", "despite the risk", "everyone says", "i just know", "gut feeling tells me"]


@dataclass
class ThesisEntry:
    symbol: str
    buy_date: str
    thesis: str
    target_price: float | None = None
    review_interval_days: int = 90

    def is_due_for_review(self, today: date | None = None) -> bool:
        today = today or date.today()
        bought = date.fromisoformat(self.buy_date)
        return (today - bought).days >= self.review_interval_days


class ThesisJournal:
    def __init__(self, path: str = "thesis_journal.json"):
        self.path = path
        self.entries: list[ThesisEntry] = self._load()

    def _load(self) -> list[ThesisEntry]:
        if not os.path.exists(self.path):
            return []
        with open(self.path) as f:
            return [ThesisEntry(**e) for e in json.load(f)]

    def _save(self):
        with open(self.path, "w") as f:
            json.dump([asdict(e) for e in self.entries], f, indent=2)

    def log(self, entry: ThesisEntry) -> None:
        self.entries.append(entry)
        self._save()

    def due_for_review(self) -> list[ThesisEntry]:
        return [e for e in self.entries if e.is_due_for_review()]


def detect_bias(thesis_text: str) -> dict:
    lowered = thesis_text.lower()
    overconfidence_hits = [p for p in OVERCONFIDENCE_PHRASES if p in lowered]
    confirmation_hits = [p for p in CONFIRMATION_BIAS_PHRASES if p in lowered]
    return {
        "overconfidence_flags": overconfidence_hits,
        "confirmation_bias_flags": confirmation_hits,
        "clean": not overconfidence_hits and not confirmation_hits,
    }
