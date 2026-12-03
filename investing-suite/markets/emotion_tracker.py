"""#16 Emotion and discipline tracker: logs a mental-state score per trade and
correlates it with P&L outcomes."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class MoodEntry:
    trade_id: str
    mood_score: int  # 1 (very anxious/impulsive) .. 5 (calm/disciplined)
    pnl: float
    note: str = ""


def analyze_mood_pnl(entries: list[MoodEntry]) -> dict:
    df = pd.DataFrame([{"mood_score": e.mood_score, "pnl": e.pnl} for e in entries])
    if df.empty:
        return {"correlation": None, "avg_pnl_by_mood": {}}
    avg_by_mood = df.groupby("mood_score")["pnl"].mean().round(2).to_dict()
    correlation = round(float(df["mood_score"].corr(df["pnl"])), 3) if len(df) > 1 else None
    worst_mood = min(avg_by_mood, key=avg_by_mood.get) if avg_by_mood else None
    return {
        "correlation": correlation,
        "avg_pnl_by_mood": avg_by_mood,
        "worst_performing_mood_score": worst_mood,
        "interpretation": (
            "Negative correlation: you tend to lose money when your mood score is low (anxious/impulsive) — "
            "consider a rule to skip trading below a mood threshold."
            if correlation is not None and correlation > 0.2 else
            "No strong link detected between logged mood and P&L in this sample."
        ),
    }
