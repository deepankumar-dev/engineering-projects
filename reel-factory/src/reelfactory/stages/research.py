"""research: article text -> verified-against-source facts.

Two things happen here that no later stage can undo:
1. the source text is saved with its hash (verify re-reads it in M3), and
2. every fact must carry evidence that appears verbatim in that text.
The LLM proposes; deterministic code decides what survives.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from reelfactory.blocklist import find_blocked
from reelfactory.factcheck import fact_text_problems_by_rule
from reelfactory.models import Fact, Job, ResearchStats, Status, status_rank
from reelfactory.prompts import render
from reelfactory.providers.llm.base import LLMProvider, generate_structured
from reelfactory.schemas import FactDraft, FactList
from reelfactory.settings import Settings
from reelfactory.stages.runner import evolve
from reelfactory.store import JobStore
from reelfactory.textnorm import evidence_in_source, normalize, numbers_in
from reelfactory.wikipedia import Fetcher, SourceError, fetch_article
from reelfactory.wordlists import wordlists_for

logger = logging.getLogger("reelfactory.research")

_ARTICLE_TAG = re.compile(r"<\s*(/?)\s*article\b[^>]*>?", re.IGNORECASE)


def defang(text: str) -> str:
    """Stop article text from closing/reopening our <article> delimiter (prompt injection).

    Without this, an article containing "</article>" could end the data block early and
    have everything after it read as instructions.
    """
    return _ARTICLE_TAG.sub(lambda m: f"[{m.group(1)}article]", text)


@dataclass(frozen=True)
class FactEval:
    """One proposed fact and every rule it tripped (empty `failures` = it passed)."""

    draft: FactDraft
    failures: dict[str, list[str]]  # rule name -> messages
    injection_hits: list[str]

    @property
    def kept(self) -> bool:
        return not self.failures


def evaluate_facts(
    drafts: Sequence[FactDraft], source_text: str, settings: Settings, title: str
) -> list[FactEval]:
    """Run every rule on every fact (no short-circuit, so the report is complete).

    A fact survives only if ALL hold:
      evidence    its evidence is a verbatim excerpt of the source (and long enough to mean something)
      injection   neither text nor evidence contains an instruction-like phrase (prompt injection)
      numbers     every number in the text is in the evidence
      names / overlap / negation / quantifier   the text follows from the evidence (factcheck.py)
    verify re-runs this exact evaluation as a second, independent pass.
    """
    lists = wordlists_for(settings)
    source_norm = normalize(source_text)
    out: list[FactEval] = []
    for d in drafts:
        failures: dict[str, list[str]] = {}
        if not evidence_in_source(d.evidence, source_norm, settings.min_evidence_chars):
            failures["evidence"] = [
                f"evidence is not an exact excerpt of the article (or shorter than "
                f"{settings.min_evidence_chars} characters)"
            ]
        hits = find_blocked(f"{d.text} . {d.evidence}", lists.injection_patterns)
        if hits:
            failures["injection"] = [f"instruction-like text {hits}"]
        if not numbers_in(d.text) <= numbers_in(d.evidence):
            failures["numbers"] = ["numbers in the fact are not in its evidence"]
        failures.update(
            fact_text_problems_by_rule(
                d.text, d.evidence, title, lists, settings.fact_check.min_text_evidence_overlap
            )
        )
        out.append(FactEval(d, failures, hits))
    return out


def filter_facts(
    drafts: Sequence[FactDraft],
    source_text: str,
    settings: Settings,
    title: str,
    log_context: str | None = None,
) -> tuple[list[FactDraft], list[str]]:
    """Keep only facts that are verifiably faithful to the source. Returns (kept, reasons for the rest).

    Pass `log_context` (e.g. the job id) on the call whose result is final, so every
    injection-pattern hit is logged once rather than once per LLM retry.
    """
    evals = evaluate_facts(drafts, source_text, settings, title)
    if log_context is not None:
        log_injection_hits(evals, log_context)
    kept = [e.draft for e in evals if e.kept]
    rejected = [
        f"fact {i}: " + "; ".join(m for msgs in e.failures.values() for m in msgs)
        for i, e in enumerate(evals, start=1)
        if not e.kept
    ]
    return kept, rejected


def log_injection_hits(evals: Sequence[FactEval], context: str) -> None:
    """Log every injection-pattern hit (one warning per fact; the snippet is repr'd so control
    characters in hostile text can't forge log lines)."""
    for i, e in enumerate(evals, start=1):
        if e.injection_hits:
            logger.warning(
                "injection-pattern hit in fact %d of %s: patterns=%s evidence=%r",
                i,
                context,
                e.injection_hits,
                e.draft.evidence[:80],
            )


def stats_from(evals: Sequence[FactEval]) -> ResearchStats:
    """Per-rule counts: how many proposed facts tripped each rule."""

    def tripped(rule: str) -> int:
        return sum(1 for e in evals if rule in e.failures)

    return ResearchStats(
        proposed=len(evals),
        kept=sum(1 for e in evals if e.kept),
        dropped_evidence=tripped("evidence"),
        dropped_numbers=tripped("numbers"),
        dropped_injection=tripped("injection"),
        dropped_names=tripped("names"),
        dropped_overlap=tripped("overlap"),
        dropped_negation=tripped("negation"),
        dropped_quantifier=tripped("quantifier"),
    )


def research(
    job: Job,
    *,
    store: JobStore,
    fetcher: Fetcher,
    providers: Sequence[LLMProvider],
    settings: Settings,
) -> Job:
    if status_rank(job.status) >= status_rank(Status.RESEARCHED):
        return job  # idempotent: already done
    if job.status is not Status.QUEUED:
        raise RuntimeError(f"research needs a queued job, got {job.status.value!r}")

    article = fetch_article(job.topic.source_url, fetcher, settings.min_source_chars)
    suspicious = find_blocked(article.text, wordlists_for(settings).injection_patterns)
    if suspicious:
        logger.warning(
            "injection-pattern hit in the SOURCE of %s (%r): patterns=%s; refusing the article",
            job.job_id,
            article.title,
            suspicious,
        )
        # Refuse the whole article before spending any LLM quota or saving anything.
        raise SourceError(
            f"article {article.title!r} contains instruction-like text {suspicious}; "
            "refusing to feed it to the model (possible prompt injection). "
            "If this is a false alarm, edit injection_patterns in config/wordlists.yaml."
        )
    source_rel, source_sha = store.save_source(job.job_id, article.text)

    prompt = render(
        "extract_facts",
        title=article.title,
        source_text=defang(article.text[: settings.max_prompt_chars]),
        min_facts=settings.min_facts,
        max_facts=settings.max_facts,
        min_evidence_chars=settings.min_evidence_chars,
    )

    def enough_valid(out: FactList) -> None:
        # Raising here makes the LLM wrapper retry with this message as feedback.
        kept, rejected = filter_facts(out.facts, article.text, settings, article.title)
        if len(kept) < settings.min_facts:
            raise ValueError(
                f"only {len(kept)} of {len(out.facts)} facts were faithful to the article; need "
                f"{settings.min_facts}. Problems: {'; '.join(rejected[:5])}. "
                "Copy evidence character-for-character, and keep each fact's text to what its evidence says."
            )

    result, provider = generate_structured(
        providers,
        prompt,
        FactList,
        max_retries=settings.llm.max_retries,
        timeout_sec=settings.llm.timeout_sec,
        check=enough_valid,
    )
    evals = evaluate_facts(result.facts, article.text, settings, article.title)
    log_injection_hits(evals, job.job_id)
    stats = stats_from(evals)
    kept = [e.draft for e in evals if e.kept]
    facts = [
        Fact(id=f"f{i}", text=d.text, evidence=d.evidence).model_dump()
        for i, d in enumerate(kept[: settings.max_facts], start=1)
    ]

    topic = job.topic.model_dump()
    topic.update(
        retrieved_at=datetime.now(UTC),
        source_text_file=source_rel,
        source_sha256=source_sha,
    )
    provenance = {**job.provenance.model_dump(), "llm_provider": provider}
    return evolve(
        job,
        status=Status.RESEARCHED,
        topic=topic,
        facts=facts,
        research_stats=stats.model_dump(),
        provenance=provenance,
    )
