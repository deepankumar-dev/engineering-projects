"""verify: the gate. Nothing is rendered or published unless this passes.

Layers, cheapest and most reliable first. Every deterministic layer runs so
the report lists all problems at once. The LLM layer runs only if they all
pass (a job that has already failed doesn't need to spend free-tier quota).
Fail closed: an unreachable LLM fails the job, it never defaults to "ok".
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from reelfactory.blocklist import find_blocked
from reelfactory.grounding import Unit, build_units, check_grounding, check_image_prompt_names
from reelfactory.models import Checks, Fact, Job, Status, content_digest, status_rank
from reelfactory.prompts import render
from reelfactory.providers.llm.base import LLMProvider, generate_structured
from reelfactory.schemas import ClaimVerdicts, FactDraft
from reelfactory.settings import Settings
from reelfactory.stages.research import filter_facts
from reelfactory.stages.runner import ReportedFailure, evolve
from reelfactory.store import JobStore, SourceTampered
from reelfactory.textnorm import normalize

_STANCES = (
    "Check each claim carefully against the facts.",
    "Assume the writer made mistakes. Hunt for claims that go beyond, exaggerate, reverse, "
    "negate or invent causes that the facts do not state.",
)


class VerificationFailed(ReportedFailure):
    failure_kind = "verification"  # the script was judged wrong: a rewrite can help, a retry cannot

    def __init__(self, checks: Checks) -> None:
        shown = checks.unsupported_claims[:5] + [f"blocked: {t}" for t in checks.blocked_terms_found[:5]]
        more = len(checks.unsupported_claims) + len(checks.blocked_terms_found) - len(shown)
        summary = "; ".join(shown) + (f"; ... and {more} more" if more > 0 else "")
        super().__init__(f"verification failed: {summary}", {"checks": checks.model_dump()})
        self.checks = checks


# ---------------- deterministic layers ----------------


def check_source(job: Job, store: JobStore, settings: Settings) -> list[str]:
    """Source text unchanged since research, and every fact's evidence is still in it."""
    try:
        source = store.load_source(job)
    except SourceTampered as e:
        return [f"[source] {e}"]
    # Re-run research's exact fact filter as an independent second pass (evidence in source,
    # no injection text, numbers, and fact text faithful to its evidence).
    _, rejected = filter_facts(
        [FactDraft(text=f.text, evidence=f.evidence) for f in job.facts],
        source,
        settings,
        job.topic.title,
        log_context=job.job_id,
    )
    return [f"[source] {r}" for r in rejected]


def check_blocked(job: Job, terms: list[str]) -> list[str]:
    """Blocked terms in image prompts (named characters / brands)."""
    assert job.script is not None
    found = []
    for s in job.script.scenes:
        found += [f"scene {s.id}: {t}" for t in find_blocked(s.image_prompt, terms)]
    return found


def check_compliance(job: Job) -> list[str]:
    assert job.post is not None
    problems = []
    if not job.post.ai_label:
        problems.append("[compliance] post.ai_label must be true")
    if job.topic.source_url not in job.post.source_credit:
        problems.append("[compliance] post.source_credit must name the source URL (CC BY-SA attribution)")
    return problems


# ---------------- LLM layer ----------------


def judge_verdicts(
    verdicts: ClaimVerdicts, units: Sequence[Unit], job: Job, min_quote_chars: int
) -> list[str]:
    """Turn the verifier's answer into problems, trusting nothing it says without a checkable quote."""
    allowed = {u.id: set(u.fact_ids) for u in units}
    facts = {f.id: f for f in job.facts}
    problems = []
    for v in verdicts.verdicts:
        if v.unit not in allowed:
            continue  # coverage check reports unknown units separately
        if not v.supported:
            problems.append(f"[{v.unit}] unsupported: {v.claim} ({v.reason or 'no reason given'})")
            continue
        fact = facts.get(v.fact_id)
        quote = normalize(v.quote)
        valid = (
            fact is not None
            and v.fact_id in allowed[v.unit]
            and len(quote) >= min_quote_chars
            and (quote in normalize(fact.text) or quote in normalize(fact.evidence))
        )
        if not valid:
            problems.append(
                f"[{v.unit}] claim '{v.claim}' was marked supported without a valid quote "
                f"from an allowed fact (fact_id={v.fact_id!r})"
            )
    return problems


class VerifierNotIndependent(ReportedFailure):
    def __init__(self, message: str) -> None:
        super().__init__(message, {})


def independent_chain(providers: Sequence[LLMProvider], writer: str) -> list[LLMProvider]:
    """Providers other than the one that wrote the script, a different company's model first.

    The writer is the exact name recorded in provenance (e.g. "gemini:gemini-3.5-flash-lite"); another
    model of the same family is acceptable but ranked after a different family (e.g. groq).
    """
    family = writer.partition(":")[0]
    others = [p for p in providers if p.name != writer]
    return sorted(
        others, key=lambda p: p.name.partition(":")[0] == family
    )  # stable: False (other family) first


def llm_pass(
    job: Job,
    units: list[Unit],
    providers: Sequence[LLMProvider],
    settings: Settings,
    index: int,
    used: set[str] | None = None,
) -> list[str]:
    ordered = units if index % 2 == 0 else list(reversed(units))  # vary order between passes
    prompt = render(
        "verify_claims",
        stance=_STANCES[index % len(_STANCES)],
        min_quote_chars=settings.verify.min_quote_chars,
        facts=json.dumps(
            [{"id": f.id, "text": f.text, "evidence": f.evidence} for f in job.facts], ensure_ascii=False
        ),
        units=json.dumps(
            [{"unit": u.id, "text": u.text, "allowed_fact_ids": list(u.fact_ids)} for u in ordered],
            ensure_ascii=False,
        ),
    )
    expected = {u.id for u in units}

    def covers_every_unit(out: ClaimVerdicts) -> None:
        missing = sorted(expected - {v.unit for v in out.verdicts})
        if missing:
            raise ValueError(f"your answer is missing these units: {missing}")

    verdicts, answered_by = generate_structured(
        providers,
        prompt,
        ClaimVerdicts,
        max_retries=settings.llm.max_retries,
        timeout_sec=settings.llm.timeout_sec,
        check=covers_every_unit,
    )
    if used is not None:
        used.add(answered_by)
    return judge_verdicts(verdicts, units, job, settings.verify.min_quote_chars)


def judge_fact_verdicts(verdicts: ClaimVerdicts, fact: Fact, min_quote_chars: int) -> list[str]:
    """A fact unit passes only if every claim is supported by a quote found in THAT fact's evidence.

    The quote must come from the evidence (not from fact.text): the whole point is to check the
    text against the evidence, so the text can't be allowed to vouch for itself.
    """
    unit = f"fact:{fact.id}"
    evidence = normalize(fact.evidence)
    problems = []
    for v in verdicts.verdicts:
        if v.unit != unit:
            continue
        if not v.supported:
            problems.append(
                f"[{unit}] unsupported by its evidence: {v.claim} ({v.reason or 'no reason given'})"
            )
            continue
        quote = normalize(v.quote)
        if len(quote) < min_quote_chars or quote not in evidence:
            problems.append(
                f"[{unit}] claim '{v.claim}' was marked supported without a valid quote from the evidence"
            )
    return problems


def fact_llm_pass(
    fact: Fact,
    providers: Sequence[LLMProvider],
    settings: Settings,
    index: int,
    used: set[str] | None = None,
) -> list[str]:
    """Ask the verifier about ONE fact, showing it only that fact's text and evidence."""
    unit = f"fact:{fact.id}"
    prompt = render(
        "verify_fact",
        stance=_STANCES[index % len(_STANCES)],
        unit_id=unit,
        fact_id=fact.id,
        text=fact.text,
        evidence=fact.evidence,
        min_quote_chars=settings.verify.min_quote_chars,
    )

    def has_a_verdict_for_this_fact(out: ClaimVerdicts) -> None:
        if not any(v.unit == unit for v in out.verdicts):
            raise ValueError(f"your answer has no verdict with unit {unit!r}")

    verdicts, answered_by = generate_structured(
        providers,
        prompt,
        ClaimVerdicts,
        max_retries=settings.llm.max_retries,
        timeout_sec=settings.llm.timeout_sec,
        check=has_a_verdict_for_this_fact,
    )
    if used is not None:
        used.add(answered_by)
    return judge_fact_verdicts(verdicts, fact, settings.verify.min_quote_chars)


def cited_facts(job: Job) -> list[Fact]:
    """Facts that some scene cites. Uncited facts are never published, so they are not LLM-checked."""
    assert job.script is not None
    cited = {fid for s in job.script.scenes for fid in s.fact_ids}
    return [f for f in job.facts if f.id in cited]


# ---------------- the stage ----------------


def verify(
    job: Job,
    *,
    store: JobStore,
    providers: Sequence[LLMProvider],
    settings: Settings,
    blocked_terms: list[str],
) -> Job:
    if status_rank(job.status) >= status_rank(Status.VERIFIED):
        return job  # idempotent
    if job.status is not Status.SCRIPTED or job.script is None or job.post is None:
        raise RuntimeError(f"verify needs a scripted job, got {job.status.value!r}")

    problems = [
        *check_source(job, store, settings),
        *check_grounding(job),
        *check_image_prompt_names(job, settings.verify.allowed_capitalized),
        *check_compliance(job),
    ]
    blocked = check_blocked(job, blocked_terms)

    used: set[str] = set()
    independent = False
    if not problems and not blocked:
        writer = job.provenance.llm_provider
        chain: Sequence[LLMProvider] = providers
        if settings.verify.require_independent_verifier:
            chain = independent_chain(providers, writer) if writer else []
            if not chain:
                raise VerifierNotIndependent(
                    f"no independent verifier: the script was written by {writer or '(unknown)'!r} and "
                    f"llm.providers offers no other model. Add a second provider (e.g. groq with "
                    f"GROQ_API_KEY) or set verify.require_independent_verifier: false to accept self-review"
                )
        units = build_units(job)
        facts = cited_facts(job)
        for i in range(settings.verify.llm_passes):
            problems += llm_pass(job, units, chain, settings, i, used)  # LLM down -> raises -> job fails
            for fact in facts:  # each fact judged alone, against its own evidence only
                problems += fact_llm_pass(fact, chain, settings, i, used)
        independent = bool(job.provenance.llm_provider) and job.provenance.llm_provider not in used

    if problems or blocked:
        raise VerificationFailed(
            Checks(
                claims_verified=False,
                unsupported_claims=problems,
                blocked_terms_found=blocked,
                verifier_providers=sorted(used),  # who judged, recorded on failure too
                verifier_independent=independent,
            )
        )

    checks = Checks(
        claims_verified=True,
        content_sha256=content_digest(job.script, job.post),
        verifier_providers=sorted(used),
        verifier_independent=independent,
    )
    return evolve(job, status=Status.VERIFIED, checks=checks.model_dump())
