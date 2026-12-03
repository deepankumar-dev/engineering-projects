"""#89 Reframe assistant: detects common CBT cognitive distortions in a
negative thought and offers a realistic, kinder reframe template. Keyword +
template based (not an LLM) — genuinely useful for the most common distortion
patterns, and the natural extension point for an LLM rewrite is `reframe`."""
from __future__ import annotations

import re
from dataclasses import dataclass

DISTORTION_PATTERNS = {
    "all_or_nothing": [r"\balways\b", r"\bnever\b", r"\bevery time\b", r"\bcompletely\b"],
    "catastrophizing": [r"\bdisaster\b", r"\bruined\b", r"\bworst\b", r"\bcatastrophe\b", r"\bcan't handle\b"],
    "mind_reading": [r"\bthey think\b", r"\beveryone thinks\b", r"\bthey must think\b", r"\bpeople think\b"],
    "labeling": [r"\bi'?m (a |such a )?(failure|idiot|loser|stupid|worthless)\b"],
    "should_statements": [r"\bi should have\b", r"\bi must\b", r"\bshould always\b"],
}

REFRAME_TEMPLATES = {
    "all_or_nothing": "Is this really true 100% of the time, or are you generalizing from one instance? "
                       "What's a more accurate, partial version of this statement?",
    "catastrophizing": "What's the most likely outcome here, not just the worst one? "
                        "Even if it goes badly, what would you actually do next?",
    "mind_reading": "You can't know for certain what others are thinking — what's the actual evidence for this, "
                     "versus what you're assuming?",
    "labeling": "One mistake or trait doesn't define your whole identity. What would you say to a friend "
                "who described themselves this way?",
    "should_statements": "Where does this 'should' come from — is it a fair standard, or an unnecessarily "
                          "harsh one? What would a more flexible expectation look like?",
}


@dataclass
class ReframeResult:
    original_thought: str
    distortions_detected: list[str]
    prompts: list[str]


def detect_distortions(thought: str) -> list[str]:
    lowered = thought.lower()
    return [name for name, patterns in DISTORTION_PATTERNS.items() if any(re.search(p, lowered) for p in patterns)]


def reframe(thought: str) -> ReframeResult:
    distortions = detect_distortions(thought)
    prompts = [REFRAME_TEMPLATES[d] for d in distortions] or [
        "What's a more balanced way to look at this situation?"
    ]
    return ReframeResult(original_thought=thought, distortions_detected=distortions, prompts=prompts)
