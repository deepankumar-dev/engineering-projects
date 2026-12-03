"""#95 Accountability partner system: pairs two people and tracks whether
both actually checked in this week — the value is in the mutual visibility,
not either person's log alone."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class Partnership:
    person_a: str
    person_b: str
    checkins: dict[str, set[str]] = field(default_factory=dict)  # week_start_iso -> {names who checked in}

    def _week_key(self, day: date) -> str:
        return (day - timedelta(days=day.weekday())).isoformat()

    def check_in(self, person: str, day: date | None = None) -> None:
        if person not in (self.person_a, self.person_b):
            raise ValueError(f"{person} is not part of this partnership")
        key = self._week_key(day or date.today())
        self.checkins.setdefault(key, set()).add(person)

    def week_status(self, day: date | None = None) -> dict:
        key = self._week_key(day or date.today())
        checked_in = self.checkins.get(key, set())
        return {
            "week_of": key,
            self.person_a: self.person_a in checked_in,
            self.person_b: self.person_b in checked_in,
            "both_checked_in": {self.person_a, self.person_b}.issubset(checked_in),
        }

    def mutual_streak(self, today: date | None = None) -> int:
        today = today or date.today()
        streak = 0
        cursor = today
        while True:
            key = self._week_key(cursor)
            if {self.person_a, self.person_b}.issubset(self.checkins.get(key, set())):
                streak += 1
                cursor -= timedelta(weeks=1)
            else:
                break
        return streak
