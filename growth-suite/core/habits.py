"""#88 Habit builder (streaks, identity framing, honest relapse handling) and
#90 win logger (small daily wins, replayed when you feel low) — grouped since
both are "log a positive daily event, track a streak, help on a bad day."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class Habit:
    name: str
    identity_statement: str  # e.g. "I am someone who exercises daily"
    completed_dates: set[str] = field(default_factory=set)

    def mark_done(self, day: date | None = None) -> None:
        self.completed_dates.add((day or date.today()).isoformat())

    def current_streak(self, today: date | None = None) -> int:
        today = today or date.today()
        streak, cursor = 0, today
        while cursor.isoformat() in self.completed_dates:
            streak += 1
            cursor -= timedelta(days=1)
        return streak

    def relapse_message(self, today: date | None = None) -> str | None:
        """Returns an honest, non-shaming nudge if a streak was just broken — never
        pretends nothing happened, but frames the miss as data, not identity failure."""
        today = today or date.today()
        yesterday = today - timedelta(days=1)
        if yesterday.isoformat() in self.completed_dates and today.isoformat() not in self.completed_dates:
            return (f"You broke a streak on '{self.name}' — that's one missed day, not a failed identity. "
                    f"'{self.identity_statement}' is still true; the next rep starts today.")
        return None


@dataclass
class Win:
    text: str
    date: date = field(default_factory=date.today)


class WinLog:
    def __init__(self):
        self.wins: list[Win] = []

    def log(self, text: str, day: date | None = None) -> None:
        self.wins.append(Win(text=text, date=day or date.today()))

    def replay_random(self, n: int = 3, seed: int | None = None) -> list[Win]:
        import random
        rng = random.Random(seed)
        if not self.wins:
            return []
        return rng.sample(self.wins, min(n, len(self.wins)))

    def recent(self, days: int = 7) -> list[Win]:
        cutoff = date.today() - timedelta(days=days)
        return [w for w in self.wins if w.date >= cutoff]
