"""#19 IPO analyzer: extracts text from a DRHP PDF and pulls out the risk
factors section plus mentions of key financial terms. This is a keyword/
section-based extractor, not an LLM summarizer — swap `summarize_risks` for an
LLM call over the extracted section if you want prose summaries instead of
the raw matched sentences.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from pypdf import PdfReader


@dataclass
class DrhpSummary:
    page_count: int
    risk_factor_sentences: list[str]
    financial_mentions: dict[str, int]


FINANCIAL_KEYWORDS = ["revenue", "profit", "loss", "ebitda", "debt", "promoter", "litigation", "related party"]


def extract_text(pdf_path: str) -> str:
    reader = PdfReader(pdf_path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def find_risk_factors(text: str, max_sentences: int = 15) -> list[str]:
    match = re.search(r"risk factors(.{500,20000}?)(?:table of contents|our business|section)", text, re.I | re.S)
    section = match.group(1) if match else text
    sentences = re.split(r"(?<=[.!?])\s+", section)
    risky = [s.strip() for s in sentences if len(s.strip()) > 40 and re.search(r"\brisk\b", s, re.I)]
    return risky[:max_sentences]


def count_financial_mentions(text: str) -> dict[str, int]:
    lowered = text.lower()
    return {kw: lowered.count(kw) for kw in FINANCIAL_KEYWORDS}


def analyze_drhp(pdf_path: str) -> DrhpSummary:
    text = extract_text(pdf_path)
    reader = PdfReader(pdf_path)
    return DrhpSummary(
        page_count=len(reader.pages),
        risk_factor_sentences=find_risk_factors(text),
        financial_mentions=count_financial_mentions(text),
    )
