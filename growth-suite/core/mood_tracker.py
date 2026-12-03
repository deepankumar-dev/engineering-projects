"""#87 Mood tracker: correlates mood with sleep, exercise, screen time and work
hours to surface which factors actually move your mood."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class DayLog:
    mood_score: int  # 1-10
    sleep_hours: float
    exercise_minutes: float
    screen_time_hours: float
    work_hours: float


def correlate_factors(logs: list[DayLog]) -> dict[str, float | None]:
    df = pd.DataFrame([vars(l) for l in logs])
    if len(df) < 2:
        return {"sleep_hours": None, "exercise_minutes": None, "screen_time_hours": None, "work_hours": None}
    return {
        factor: round(float(df["mood_score"].corr(df[factor])), 3)
        for factor in ["sleep_hours", "exercise_minutes", "screen_time_hours", "work_hours"]
    }


def strongest_influence(logs: list[DayLog]) -> str | None:
    correlations = correlate_factors(logs)
    valid = {k: v for k, v in correlations.items() if v is not None}
    if not valid:
        return None
    return max(valid, key=lambda k: abs(valid[k]))
