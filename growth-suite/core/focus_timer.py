"""#92 Focus/deep work timer: Pomodoro-style sessions with distraction logging
and weekly reports."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta


@dataclass
class FocusSession:
    start: datetime
    planned_minutes: int
    distractions: list[str] = field(default_factory=list)
    end: datetime | None = None

    def log_distraction(self, note: str) -> None:
        self.distractions.append(note)

    def finish(self, end: datetime | None = None) -> None:
        self.end = end or datetime.now()

    @property
    def actual_minutes(self) -> float | None:
        if self.end is None:
            return None
        return round((self.end - self.start).total_seconds() / 60, 1)


def weekly_report(sessions: list[FocusSession], week_of: date | None = None) -> dict:
    week_of = week_of or date.today()
    week_start = week_of - timedelta(days=week_of.weekday())
    week_end = week_start + timedelta(days=7)

    in_week = [s for s in sessions if week_start <= s.start.date() < week_end and s.end is not None]
    total_minutes = sum(s.actual_minutes for s in in_week)
    total_distractions = sum(len(s.distractions) for s in in_week)

    return {
        "week_of": week_start.isoformat(),
        "sessions": len(in_week),
        "total_focus_minutes": round(total_minutes, 1),
        "avg_session_minutes": round(total_minutes / len(in_week), 1) if in_week else 0.0,
        "total_distractions": total_distractions,
        "distractions_per_session": round(total_distractions / len(in_week), 2) if in_week else 0.0,
    }
