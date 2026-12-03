"""#27 Earnings call transcript analyzer: scores management sentiment and
flags hedging language from a plain-text transcript. Rule-based (word lists),
not an LLM classifier — accurate enough to be directionally useful and fully
auditable (you can see exactly which words drove the score)."""
from __future__ import annotations

import re
from dataclasses import dataclass

POSITIVE_WORDS = ["growth", "strong", "record", "confident", "robust", "momentum", "improve", "opportunity"]
NEGATIVE_WORDS = ["decline", "weak", "challenging", "headwind", "pressure", "concern", "slowdown", "loss"]
HEDGING_PHRASES = [
    "we believe", "to the best of our knowledge", "may not", "cannot guarantee", "subject to",
    "it is possible that", "no assurance", "we expect, although", "somewhat uncertain", "difficult to predict",
]


@dataclass
class TranscriptAnalysis:
    sentiment_score: float  # -1..+1
    positive_hits: int
    negative_hits: int
    hedging_sentences: list[str]
    hedging_density_pct: float  # hedging sentences / total sentences


def analyze_transcript(text: str) -> TranscriptAnalysis:
    lowered = text.lower()
    pos = sum(len(re.findall(rf"\b{w}\b", lowered)) for w in POSITIVE_WORDS)
    neg = sum(len(re.findall(rf"\b{w}\b", lowered)) for w in NEGATIVE_WORDS)
    total = pos + neg
    sentiment = round((pos - neg) / total, 3) if total else 0.0

    sentences = re.split(r"(?<=[.!?])\s+", text)
    hedging_sentences = [s.strip() for s in sentences if any(p in s.lower() for p in HEDGING_PHRASES)]
    density = round(100 * len(hedging_sentences) / len(sentences), 1) if sentences else 0.0

    return TranscriptAnalysis(
        sentiment_score=sentiment, positive_hits=pos, negative_hits=neg,
        hedging_sentences=hedging_sentences, hedging_density_pct=density,
    )
