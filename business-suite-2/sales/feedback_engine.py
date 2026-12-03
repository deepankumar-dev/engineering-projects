"""#59 Customer feedback and review engine: drafts a review request after a
purchase and scores incoming review sentiment (word-list based, same approach
as the earnings-call analyzer in investing-suite — swap in an LLM for nuance)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

POSITIVE_WORDS = ["great", "excellent", "love", "amazing", "fast", "helpful", "recommend", "happy"]
NEGATIVE_WORDS = ["bad", "slow", "rude", "broken", "disappointed", "poor", "terrible", "refund"]


@dataclass
class Review:
    customer_name: str
    text: str
    rating: int  # 1-5


def draft_review_request(customer_name: str, purchase_date: date, delay_days: int = 3) -> dict:
    send_on = purchase_date + timedelta(days=delay_days)
    message = (f"Hi {customer_name}, thanks for your recent purchase! We'd love to hear how it went — "
               f"could you leave us a quick review?")
    return {"customer_name": customer_name, "send_on": send_on.isoformat(), "message": message}


def score_sentiment(text: str) -> float:
    lowered = text.lower()
    pos = sum(lowered.count(w) for w in POSITIVE_WORDS)
    neg = sum(lowered.count(w) for w in NEGATIVE_WORDS)
    total = pos + neg
    return round((pos - neg) / total, 3) if total else 0.0


def analyze_reviews(reviews: list[Review]) -> dict:
    avg_rating = round(sum(r.rating for r in reviews) / len(reviews), 2) if reviews else 0.0
    flagged = [r for r in reviews if r.rating <= 2 or score_sentiment(r.text) < -0.2]
    return {"avg_rating": avg_rating, "total_reviews": len(reviews),
            "flagged_for_followup": [r.customer_name for r in flagged]}
