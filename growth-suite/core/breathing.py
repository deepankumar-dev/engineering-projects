"""#97 Breathing and grounding companion: generates timed phase sequences for
standard breathing techniques (box breathing, 4-7-8), triggerable by a
logged stress signal."""
from __future__ import annotations

from dataclasses import dataclass

PATTERNS = {
    "box": [("inhale", 4), ("hold", 4), ("exhale", 4), ("hold", 4)],
    "4-7-8": [("inhale", 4), ("hold", 7), ("exhale", 8)],
    "coherent": [("inhale", 5), ("exhale", 5)],
}


@dataclass
class BreathingPhase:
    phase: str
    seconds: int
    cycle_number: int


def generate_session(pattern: str, cycles: int = 4) -> list[BreathingPhase]:
    if pattern not in PATTERNS:
        raise ValueError(f"Unknown pattern {pattern!r}. Choose from {list(PATTERNS)}")
    phases = []
    for cycle in range(1, cycles + 1):
        for phase_name, seconds in PATTERNS[pattern]:
            phases.append(BreathingPhase(phase=phase_name, seconds=seconds, cycle_number=cycle))
    return phases


def session_duration_seconds(pattern: str, cycles: int = 4) -> int:
    return sum(seconds for _, seconds in PATTERNS[pattern]) * cycles


def recommend_pattern(stress_level: int) -> str:
    """stress_level: 1 (calm) - 10 (very stressed)."""
    if stress_level >= 7:
        return "4-7-8"   # longer exhale, stronger parasympathetic activation
    if stress_level >= 4:
        return "box"
    return "coherent"
