"""#86 Daily positivity app (morning intention, evening reflection, gratitude
log) and #96 evening wind-down assistant — grouped together since both are
the same "structured daily journal" pattern, just at different times of day."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class DailyEntry:
    date: date = field(default_factory=date.today)
    morning_intention: str = ""
    gratitude: list[str] = field(default_factory=list)
    evening_reflection: str = ""
    tomorrow_plan: str = ""


class ReflectionJournal:
    def __init__(self):
        self.entries: dict[str, DailyEntry] = {}

    def _get_or_create(self, day: date) -> DailyEntry:
        key = day.isoformat()
        if key not in self.entries:
            self.entries[key] = DailyEntry(date=day)
        return self.entries[key]

    def set_morning_intention(self, intention: str, day: date | None = None) -> None:
        entry = self._get_or_create(day or date.today())
        entry.morning_intention = intention

    def log_gratitude(self, items: list[str], day: date | None = None) -> None:
        entry = self._get_or_create(day or date.today())
        entry.gratitude.extend(items)

    def wind_down(self, reflection: str, tomorrow_plan: str, day: date | None = None) -> DailyEntry:
        """Evening wind-down: capture today's reflection + set tomorrow's plan in one step."""
        entry = self._get_or_create(day or date.today())
        entry.evening_reflection = reflection
        entry.tomorrow_plan = tomorrow_plan
        return entry

    def gratitude_streak(self, today: date | None = None) -> int:
        today = today or date.today()
        streak = 0
        cursor = today
        while cursor.isoformat() in self.entries and self.entries[cursor.isoformat()].gratitude:
            streak += 1
            cursor -= timedelta(days=1)
        return streak
