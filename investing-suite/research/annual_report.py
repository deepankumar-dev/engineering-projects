"""#26 Annual report summarizer: extracts key metrics, risk mentions and a
management-tone signal from an annual report PDF, using keyword/regex
extraction rather than an LLM (swap in an LLM call over the extracted
sections for prose summaries — this gives you the sections to feed it)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from pypdf import PdfReader

POSITIVE_TONE_WORDS = ["growth", "record", "strong", "robust", "confident", "opportunity", "resilient"]
NEGATIVE_TONE_WORDS = ["challenging", "decline", "headwind", "uncertain", "weak", "pressure", "caution"]
METRIC_PATTERNS = {
    "revenue": r"revenue[^.\n]{0,80}?(?:rs\.?|inr)?\s?([\d,]+\.?\d*)\s?(crore|cr|lakh|million|billion)?",
    "net_profit": r"net profit[^.\n]{0,80}?(?:rs\.?|inr)?\s?([\d,]+\.?\d*)\s?(crore|cr|lakh|million|billion)?",
    "ebitda": r"ebitda[^.\n]{0,80}?(?:rs\.?|inr)?\s?([\d,]+\.?\d*)\s?(crore|cr|lakh|million|billion)?",
}


@dataclass
class AnnualReportSummary:
    page_count: int
    metric_mentions: dict[str, list[str]]
    risk_sentences: list[str]
    tone_score: float  # -1 (very negative) .. +1 (very positive)


def extract_text(pdf_path: str) -> str:
    reader = PdfReader(pdf_path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def extract_metrics(text: str) -> dict[str, list[str]]:
    lowered = text.lower()
    return {name: re.findall(pattern, lowered)[:5] for name, pattern in METRIC_PATTERNS.items()}


def extract_risk_sentences(text: str, max_sentences: int = 15) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text)
    return [s.strip() for s in sentences if len(s.strip()) > 40 and re.search(r"\brisk\b", s, re.I)][:max_sentences]


def tone_score(text: str) -> float:
    lowered = text.lower()
    pos = sum(lowered.count(w) for w in POSITIVE_TONE_WORDS)
    neg = sum(lowered.count(w) for w in NEGATIVE_TONE_WORDS)
    total = pos + neg
    return round((pos - neg) / total, 3) if total else 0.0


def summarize_annual_report(pdf_path: str) -> AnnualReportSummary:
    text = extract_text(pdf_path)
    reader = PdfReader(pdf_path)
    return AnnualReportSummary(
        page_count=len(reader.pages),
        metric_mentions=extract_metrics(text),
        risk_sentences=extract_risk_sentences(text),
        tone_score=tone_score(text),
    )
