"""#94 Goal decomposition tool: breaks a big goal into weekly actions and
tracks check-ins against them."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta


@dataclass
class WeeklyAction:
    week_number: int
    action: str
    done: bool = False


@dataclass
class Goal:
    title: str
    start_date: date = field(default_factory=date.today)
    weekly_actions: list[WeeklyAction] = field(default_factory=list)


def decompose_goal(title: str, weekly_action_texts: list[str], start_date: date | None = None) -> Goal:
    goal = Goal(title=title, start_date=start_date or date.today())
    goal.weekly_actions = [WeeklyAction(week_number=i + 1, action=text) for i, text in enumerate(weekly_action_texts)]
    return goal


def current_week_number(goal: Goal, today: date | None = None) -> int:
    today = today or date.today()
    return ((today - goal.start_date).days // 7) + 1


def check_in(goal: Goal, week_number: int, done: bool) -> None:
    for action in goal.weekly_actions:
        if action.week_number == week_number:
            action.done = done
            return
    raise ValueError(f"No action defined for week {week_number}")


def progress_summary(goal: Goal) -> dict:
    total = len(goal.weekly_actions)
    done = sum(1 for a in goal.weekly_actions if a.done)
    return {"title": goal.title, "weeks_total": total, "weeks_done": done,
            "progress_pct": round(100 * done / total, 1) if total else 0.0}
