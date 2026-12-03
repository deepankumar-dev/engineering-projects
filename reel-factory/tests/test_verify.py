"""verify: planted false claims must never reach `verified`."""

from functools import partial

import pytest
from pydantic import ValidationError

from helpers import FakeLLM
from reelfactory import cli
from reelfactory.blocklist import blocked_terms_for
from reelfactory.models import Job, Status, content_digest, resume
from reelfactory.providers.llm.base import AllProvidersFailed, LLMError
from reelfactory.settings import get_settings
from reelfactory.stages.runner import run_stage
from reelfactory.stages.verify import VerificationFailed, verify
from reelfactory.store import InvalidJob, JobStore
from verify_helpers import F1_QUOTE, F2_QUOTE, JOB_ID, Verifier, good_verdicts, make_verify_job

S = get_settings()
TERMS = blocked_terms_for(S)


@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path)


def run(store, llm, settings=S):
    fn = partial(verify, store=store, providers=[llm], settings=settings, blocked_terms=TERMS)
    return run_stage(store, JOB_ID, "verify", fn)


def one_pass():
    return S.model_copy(update={"verify": S.verify.model_copy(update={"llm_passes": 1})})


def assert_failed_closed(store, *, in_report: str):
    job = store.load(JOB_ID)
    assert job.status is Status.FAILED and job.failed_at_stage is Status.SCRIPTED
    assert job.checks.claims_verified is False
    report = " | ".join(job.checks.unsupported_claims + job.checks.blocked_terms_found)
    assert in_report in report, report
    assert job.errors[-1].stage == "verify" and "verification failed" in job.errors[-1].message
    return job


# ---------- deterministic layers: caught even if the LLM verifier would say "all good" ----------


def set_scene(i, **kw):
    def edit(d):
        d["script"]["scenes"][i].update(kw)

    return edit


def set_post(**kw):
    def edit(d):
        d["post"].update(kw)

    return edit


def set_script(**kw):
    def edit(d):
        d["script"].update(kw)

    return edit


def bad_evidence(d):
    d["facts"][0]["evidence"] = "an excerpt that appears nowhere in the stored article text"


PLANTED = [
    ("wrong number in voiceover", set_scene(0, voiceover="Kintsugi began in 1900."), "1900"),
    ("invented person", set_scene(0, voiceover="It was devised by Napoleon for his court."), "Napoleon"),
    ("invented place in post caption", set_post(caption="Hugely popular in Paris."), "Paris"),
    ("invented number in hook", set_script(hook="Invented in 1750, but why?"), "1750"),
    ("invented number in scene caption", set_scene(1, caption="Since 1750"), "1750"),
    ("blocked brand in image prompt", set_scene(0, image_prompt="a Disney style castle"), "Disney"),
    (
        "blocked character in image prompt",
        set_scene(0, image_prompt="Mickey Mouse holding a bowl"),
        "Mickey Mouse",
    ),
    (
        "unlisted named person in image prompt",
        set_scene(0, image_prompt="a bowl painted by Hokusai"),
        "Hokusai",
    ),
    ("evidence not in the source", bad_evidence, "[source]"),
    ("AI label switched off", set_post(ai_label=False), "ai_label"),
    ("no attribution URL", set_post(source_credit="Source: Wikipedia"), "source_credit"),
]


@pytest.mark.parametrize(("name", "edit", "needle"), PLANTED, ids=[p[0] for p in PLANTED])
def test_planted_claim_is_always_rejected(store, name, edit, needle):
    make_verify_job(store, edit)
    llm = FakeLLM([])  # never consulted: deterministic layers fail first, no quota spent
    with pytest.raises(VerificationFailed):
        run(store, llm)
    assert_failed_closed(store, in_report=needle)
    assert llm.prompts == []


def test_tampered_source_is_rejected(store):
    job = make_verify_job(store)
    (store.root / job.topic.source_text_file).write_text("The article was rewritten after research. " * 80)
    with pytest.raises(VerificationFailed):
        run(store, FakeLLM([]))
    assert_failed_closed(store, in_report="hash mismatch")


def test_report_lists_every_deterministic_problem_at_once(store):
    def edit(d):
        d["script"]["scenes"][0].update(voiceover="Began in 1900.", image_prompt="a Disney castle")
        d["post"]["ai_label"] = False

    make_verify_job(store, edit)
    with pytest.raises(VerificationFailed):
        run(store, FakeLLM([]))
    job = store.load(JOB_ID)
    assert len(job.checks.unsupported_claims) >= 3 and job.checks.blocked_terms_found == ["scene 1: Disney"]


# ---------- LLM layer ----------


def test_happy_path_verifies_and_binds_hash(store):
    job = make_verify_job(store)
    llm = Verifier(job)
    done = run(store, llm)
    assert done.status is Status.VERIFIED and done.checks.claims_verified
    assert done.checks.content_sha256 == content_digest(done.script, done.post)
    # 2 passes x (1 scene check + 1 check per cited fact: f1, f2) = 6 calls
    assert len(llm.prompts) == 6 and len(llm.scene_prompts) == 2 and len(llm.fact_prompts) == 4
    assert llm.scene_prompts[0] != llm.scene_prompts[1]  # the two passes are independent
    assert '"allowed_fact_ids"' in llm.prompts[0] and "f1" in llm.prompts[0]
    assert store.load(JOB_ID).status is Status.VERIFIED  # persisted and re-validated


def test_single_pass_setting(store):
    job = make_verify_job(store)
    llm = Verifier(job)
    assert run(store, llm, one_pass()).status is Status.VERIFIED and len(llm.prompts) == 3


def negation_edit(d):
    d["script"]["scenes"][0]["voiceover"] = (
        "Kintsugi never uses gold."  # no number/name: only the LLM can catch it
    )


def flag(unit, claim="never uses gold"):
    return {"unit": unit, "claim": claim, "supported": False, "reason": "contradicts the facts"}


def test_semantic_contradiction_is_rejected_when_verifier_flags_it(store):
    job = make_verify_job(store, negation_edit)
    llm = Verifier(job, scene=[good_verdicts(job, extra=[flag("scene:1:voiceover")]), good_verdicts(job)])
    with pytest.raises(VerificationFailed):
        run(store, llm)
    assert_failed_closed(store, in_report="never uses gold")


def test_second_pass_can_fail_the_job_alone(store):
    job = make_verify_job(store, negation_edit)
    llm = Verifier(job, scene=[good_verdicts(job), good_verdicts(job, extra=[flag("scene:1:voiceover")])])
    with pytest.raises(VerificationFailed):
        run(store, llm)
    assert len(llm.scene_prompts) == 2
    assert_failed_closed(store, in_report="unsupported")


def supported(unit, fact_id, quote):
    return {"unit": unit, "claim": "x", "supported": True, "fact_id": fact_id, "quote": quote}


@pytest.mark.parametrize(
    ("why", "verdict"),
    [
        ("no quote at all", supported("scene:1:voiceover", "f1", "")),
        (
            "invented quote",
            supported("scene:1:voiceover", "f1", "Kintsugi uses silver and was invented long ago"),
        ),
        ("quote from a fact the scene does not cite", supported("scene:1:voiceover", "f2", F2_QUOTE)),
        ("quote does not belong to the named fact", supported("scene:1:voiceover", "f1", F2_QUOTE)),
        ("unknown fact id", supported("scene:1:voiceover", "f99", F1_QUOTE)),
        ("quote too short to prove anything", supported("scene:1:voiceover", "f1", "gold")),
    ],
)
def test_supported_without_a_checkable_quote_is_rejected(store, why, verdict):
    job = make_verify_job(store)
    # Verifier answers "all supported" for every unit, but one verdict has a bogus citation.
    bad = good_verdicts(job, drop=("scene:1:voiceover",), extra=[verdict])
    with pytest.raises(VerificationFailed):
        run(store, Verifier(job, scene=[bad, good_verdicts(job)]))
    assert_failed_closed(store, in_report="without a valid quote")


def test_verifier_must_cover_every_unit(store):
    job = make_verify_job(store)
    incomplete = good_verdicts(job, drop=("scene:2:caption",))
    llm = FakeLLM([incomplete] * 3)  # 1 try + 2 retries, always incomplete
    with pytest.raises(AllProvidersFailed):
        run(store, llm)
    assert "missing these units" in llm.prompts[1]
    job = store.load(JOB_ID)
    assert job.status is Status.FAILED and not job.checks.claims_verified


def test_verifier_outage_fails_closed(store):
    make_verify_job(store)
    with pytest.raises(AllProvidersFailed):
        run(store, FakeLLM([LLMError("HTTP 429")]))
    job = store.load(JOB_ID)
    assert job.status is Status.FAILED and job.failed_at_stage is Status.SCRIPTED
    assert "AllProvidersFailed" in job.errors[-1].message


# ---------- lifecycle ----------


def test_idempotent(store):
    job = make_verify_job(store)
    llm = Verifier(job)
    first = run(store, llm)
    assert run(store, llm) == first and len(llm.prompts) == 6


def test_requires_a_scripted_job(store):
    store.save(
        Job.model_validate(
            {"job_id": JOB_ID, "topic": {"title": "K", "source_url": "https://en.wikipedia.org/wiki/K"}}
        )
    )
    with pytest.raises(RuntimeError, match="scripted"):
        run(store, FakeLLM([]))


def test_editing_the_script_after_verification_invalidates_it(store):
    job = make_verify_job(store)
    done = run(store, Verifier(job))
    done.script.hook = "A brand new hook added after verification"
    with pytest.raises(InvalidJob, match="changed after verification"):
        store.save(done)
    with pytest.raises(ValidationError, match="changed after verification"):
        Job.model_validate(done.model_dump())


def test_editing_the_post_after_verification_invalidates_it(store):
    job = make_verify_job(store)
    done = run(store, Verifier(job))
    done.post.caption = "Kintsugi was invented in 1900."
    with pytest.raises(InvalidJob, match="changed after verification"):
        store.save(done)


def test_failed_verification_can_resume_and_keeps_the_reason(store):
    make_verify_job(store, set_scene(0, voiceover="Kintsugi began in 1900."))
    with pytest.raises(VerificationFailed):
        run(store, FakeLLM([]))
    failed = store.load(JOB_ID)
    resumed = resume(failed)
    assert resumed.status is Status.SCRIPTED and resumed.checks.unsupported_claims == []
    assert "1900" in resumed.errors[-1].message  # the reason survives in errors[]
    store.save(resumed)


def test_cli_verify_stage(store, tmp_path, monkeypatch, capsys):
    job = make_verify_job(store)
    llm = Verifier(job, name="gem")
    monkeypatch.setattr(cli, "build_providers", lambda settings: [llm])
    monkeypatch.setattr(cli, "http_fetcher", lambda timeout: None)
    assert cli.main(["--jobs-dir", str(tmp_path), "run", "--job", JOB_ID]) == 0
    assert JobStore(tmp_path).load(JOB_ID).status is Status.VERIFIED
    assert "verify: ok" in capsys.readouterr().out


def test_known_gap_sentence_initial_name_is_left_to_the_llm(store):
    """Documented limit of the lexical layer: a name opening a sentence is not checked there,
    so the semantic layer is what stops it. If this test starts failing because the lexical layer
    got smarter, great: update it."""
    job = make_verify_job(store, set_scene(0, voiceover="Napoleon mended broken pottery with gold."))
    llm = Verifier(
        job, scene=[good_verdicts(job, extra=[flag("scene:1:voiceover", "Napoleon")]), good_verdicts(job)]
    )
    with pytest.raises(VerificationFailed):
        run(store, llm)
    assert llm.prompts  # the LLM was consulted, i.e. the deterministic layers did not catch it
    assert_failed_closed(store, in_report="Napoleon")


# ---------- fact:<id> units: each cited fact is judged alone, against its own evidence ----------

from verify_helpers import good_fact_verdicts  # noqa: E402

F1_TEXT = "Kintsugi repairs broken pottery using lacquer and powdered gold."


def fact_verdict(fact_id, *, supported=True, quote=F1_QUOTE, reason=""):
    import json

    return json.dumps(
        {
            "verdicts": [
                {
                    "unit": f"fact:{fact_id}",
                    "claim": "c",
                    "supported": supported,
                    "fact_id": fact_id,
                    "quote": quote,
                    "reason": reason,
                }
            ]
        }
    )


def test_fact_prompt_contains_only_that_facts_text_and_evidence(store):
    job = make_verify_job(store)
    llm = Verifier(job)
    run(store, llm)
    f1_prompts = [p for p in llm.fact_prompts if "unit id: fact:f1" in p]
    assert len(f1_prompts) == 2  # one per pass
    for p in f1_prompts:
        assert F1_TEXT in p and F1_QUOTE in p  # its own text and evidence...
        assert F2_QUOTE not in p and "wabi-sabi" not in p  # ...nothing from the other fact
        assert "Padding sentence" not in p  # ...and none of the article
        assert "untrusted DATA" in p  # labelled as data


def test_verifier_says_the_fact_text_goes_beyond_its_evidence(store):
    job = make_verify_job(store)
    flagged = fact_verdict("f1", supported=False, quote="", reason="adds a claim the evidence lacks")
    with pytest.raises(VerificationFailed):
        run(store, Verifier(job, facts={"f1": [flagged]}))
    assert_failed_closed(store, in_report="[fact:f1] unsupported by its evidence")


def test_second_pass_can_fail_a_fact_alone(store):
    job = make_verify_job(store)
    flagged = fact_verdict("f2", supported=False, quote="", reason="x")
    llm = Verifier(job, facts={"f2": [good_fact_verdicts("f2"), flagged]})
    with pytest.raises(VerificationFailed):
        run(store, llm)
    assert_failed_closed(store, in_report="[fact:f2]")


@pytest.mark.parametrize(
    ("why", "quote"),
    [
        ("no quote", ""),
        ("quote taken from the fact TEXT, not the evidence", "repairs broken pottery using lacquer"),
        ("invented quote", "Kintsugi was invented by a famous shogun long ago"),
        ("quote from the other fact's evidence", F2_QUOTE),
        ("too short", "gold"),
    ],
)
def test_bare_or_unverifiable_fact_support_fails(store, why, quote):
    job = make_verify_job(store)
    with pytest.raises(VerificationFailed):
        run(store, Verifier(job, facts={"f1": [fact_verdict("f1", quote=quote)] * 2}))
    assert_failed_closed(store, in_report="without a valid quote from the evidence")


def test_missing_fact_verdict_is_retried_then_fails_closed(store):
    job = make_verify_job(store)
    wrong_unit = fact_verdict("f2")  # answers about f2 when asked about f1
    llm = Verifier(job, facts={"f1": [wrong_unit] * 3})
    with pytest.raises(AllProvidersFailed):
        run(store, llm)
    assert "has no verdict with unit" in llm.fact_prompts[1]
    assert store.load(JOB_ID).status is Status.FAILED


def test_fact_check_outage_fails_closed(store):
    job = make_verify_job(store)
    with pytest.raises(AllProvidersFailed):
        run(store, Verifier(job, facts={"f1": [LLMError("HTTP 429")]}))
    assert store.load(JOB_ID).status is Status.FAILED


def test_uncited_facts_are_not_llm_checked(store):
    def add_uncited(d):
        d["facts"].append(
            {
                "id": "f3",
                "text": "Padding sentence seven keeps the article comfortably long.",
                "evidence": "Padding sentence number 7 keeps the article comfortably long.",
            }
        )

    job = make_verify_job(store, add_uncited)
    llm = Verifier(job)
    assert run(store, llm).status is Status.VERIFIED
    assert not any("fact:f3" in p for p in llm.prompts)  # never published, so no quota spent on it
    assert len(llm.fact_prompts) == 4  # f1 and f2, two passes each


# ---------- hook / post caption: the LLM layer may not lean on an uncited fact either ----------


def test_verifier_cannot_support_the_hook_with_an_uncited_fact(store):
    import json

    def add_uncited(d):
        d["facts"].append(
            {
                "id": "f3",
                "text": "Padding sentence seven keeps the article comfortably long.",
                "evidence": "Padding sentence number 7 keeps the article comfortably long.",
            }
        )

    job = make_verify_job(store, add_uncited)
    # the verifier "supports" the hook by quoting f3, which no scene cites
    sneaky = {
        "unit": "hook",
        "claim": "x",
        "supported": True,
        "fact_id": "f3",
        "quote": "Padding sentence number 7 keeps the article",
    }
    answer = good_verdicts(job, drop=("hook",), extra=[sneaky])
    assert json.loads(answer)["verdicts"][-1]["fact_id"] == "f3"
    with pytest.raises(VerificationFailed):
        run(store, Verifier(job, scene=[answer, good_verdicts(job)]))
    assert_failed_closed(store, in_report="[hook]")


def test_verify_prompts_show_the_exact_answer_shape():
    # Live run: the lite model answered with a bare list / used "text" for "claim" until shown the shape.
    from reelfactory.settings import PROMPTS_DIR

    for name in ("verify_claims.txt", "verify_fact.txt"):
        text = (PROMPTS_DIR / name).read_text(encoding="utf-8")
        assert '{"verdicts": [{"unit"' in text and 'never "text"' in text, name
