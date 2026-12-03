"""#91 Personalised affirmation generator (built from your own values/goals,
not generic quotes) and #99 values compass (clarify values, review decisions
against them) — grouped since both operate on the same declared value list."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ValueProfile:
    values: list[str]       # e.g. ["honesty", "growth", "family"]
    goals: list[str]        # e.g. ["run a marathon", "start a business"]


AFFIRMATION_TEMPLATES = [
    "I am someone who lives by {value}, and today I'll act in a way that honors that.",
    "Every step toward {goal} matters, even the small ones.",
    "My commitment to {value} shows up in how I show up today.",
]


def generate_affirmations(profile: ValueProfile, n: int = 3, seed: int | None = None) -> list[str]:
    import random
    rng = random.Random(seed)
    affirmations = []
    for _ in range(n):
        template = rng.choice(AFFIRMATION_TEMPLATES)
        if "{value}" in template and profile.values:
            affirmations.append(template.format(value=rng.choice(profile.values)))
        elif "{goal}" in template and profile.goals:
            affirmations.append(template.format(goal=rng.choice(profile.goals)))
    return affirmations


def score_decision_against_values(decision_description: str, profile: ValueProfile) -> dict:
    lowered = decision_description.lower()
    aligned = [v for v in profile.values if v.lower() in lowered]
    conflicting = [v for v in profile.values if v.lower() not in lowered]
    return {
        "aligned_values": aligned,
        "unaddressed_values": conflicting,
        "alignment_pct": round(100 * len(aligned) / len(profile.values), 1) if profile.values else 0.0,
        "reflection_prompt": (
            f"This decision explicitly touches on {', '.join(aligned)}." if aligned else
            "This decision doesn't obviously connect to any of your stated values — worth asking why you're considering it."
        ),
    }
