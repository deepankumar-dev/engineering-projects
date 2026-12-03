# ruff: noqa: E501  (test data lines read better unwrapped)
"""M5: the Groq adapter, the call budget, and the independent verifier."""

from __future__ import annotations

import json
from functools import partial

import httpx
import pytest
from pydantic import BaseModel

from helpers import FakeLLM
from reelfactory.blocklist import blocked_terms_for
from reelfactory.models import Status
from reelfactory.providers.llm.base import (
    AllProvidersFailed,
    LLMBudgetExceeded,
    LLMError,
    LLMQuotaExhausted,
    generate_structured,
)
from reelfactory.providers.llm.budget import BudgetedProvider, CallBudget
from reelfactory.providers.llm.groq import GroqProvider
from reelfactory.settings import get_settings
from reelfactory.stages.runner import run_stage
from reelfactory.stages.verify import (
    VerifierNotIndependent,
    independent_chain,
    verify,
)
from reelfactory.store import JobStore
from verify_helpers import JOB_ID, Verifier, make_verify_job

S = get_settings()
MARKERS = ["tokens per day"]


class Out(BaseModel):
    n: int


def groq(handler, sleeps=None, key="SECRET-KEY"):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    record = sleeps if sleeps is not None else []
    return GroqProvider(model="m", quota_markers=MARKERS, api_key=key, client=client, sleep=record.append)


def reply(text: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


# ---------------- Groq adapter ----------------


def test_groq_request_shape_and_key_only_in_the_header():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"], seen["body"] = (
            str(req.url),
            req.headers["authorization"],
            json.loads(req.content),
        )
        return reply('{"n": 1}')

    assert groq(handler).generate("hello", 5) == '{"n": 1}'
    assert seen["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert seen["auth"] == "Bearer SECRET-KEY" and "SECRET-KEY" not in seen["url"]
    assert seen["body"]["model"] == "m"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["messages"] == [{"role": "user", "content": "hello"}]


def test_a_daily_quota_reply_fails_at_once_without_waiting():
    calls, sleeps = [], []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(
            429, json={"error": {"type": "tokens", "message": "Limit reached: tokens per day (TPD)"}}
        )

    with pytest.raises(LLMQuotaExhausted, match="daily quota"):
        groq(handler, sleeps).generate("x", 5)
    assert len(calls) == 1 and sleeps == []


def test_a_per_minute_limit_is_waited_out_and_retried_not_called_quota():
    calls, sleeps = [], []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(
                429, headers={"retry-after": "7"}, json={"error": {"message": "tokens per minute"}}
            )
        return reply('{"n": 2}')

    assert groq(handler, sleeps).generate("x", 5) == '{"n": 2}'
    assert len(calls) == 3 and sleeps == [7.0, 7.0]


def test_a_still_failing_rate_limit_is_a_plain_error_after_three_tries():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "tokens per minute"}})

    with pytest.raises(LLMError) as ei:
        groq(handler).generate("x", 5)
    assert not isinstance(ei.value, LLMQuotaExhausted) and "3 tries" in str(ei.value)


def test_errors_never_contain_the_key_and_bad_replies_are_provider_errors():
    def leaky(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"type": "auth", "message": "bad key SECRET-KEY"}})

    with pytest.raises(LLMError) as ei:
        groq(leaky).generate("x", 5)
    assert "SECRET-KEY" not in str(ei.value) and "[redacted]" in str(ei.value)

    with pytest.raises(LLMError, match="no usable text"):
        groq(lambda req: httpx.Response(200, json={"choices": []})).generate("x", 5)

    def timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMError, match="ReadTimeout"):
        groq(timeout).generate("x", 5)


def test_missing_key_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(LLMError, match="GROQ_API_KEY"):
        GroqProvider(model="m")


def test_quota_on_groq_moves_the_chain_to_the_next_provider():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "tokens per day"}})

    fallback = FakeLLM(['{"n": 4}'], name="b")
    obj, name = generate_structured([groq(handler), fallback], "p", Out, max_retries=0, timeout_sec=1)
    assert (obj.n, name) == (4, "b")


def test_chain_builder_knows_groq_and_requires_its_key(monkeypatch):
    from reelfactory.providers.llm import build_providers

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    s = S.model_copy(deep=True)
    s.llm.providers = ["gemini", "groq"]
    with pytest.raises(LLMError, match="GROQ_API_KEY"):  # loud, never silently dropped
        build_providers(s)
    monkeypatch.setenv("GROQ_API_KEY", "g")
    chain = build_providers(s)
    assert chain[1].name == f"groq:{S.llm.models['groq']}"
    s.llm.providers = ["groq", "groq"]
    with pytest.raises(LLMError, match="repeats"):
        build_providers(s)


def test_shipped_config_has_a_second_family_so_the_verifier_can_be_independent():
    assert any(p.startswith("groq") for p in S.llm.providers) and S.verify.require_independent_verifier


# ---------------- call budget ----------------


def test_budget_counts_every_call_including_retries_and_then_refuses():
    budget = CallBudget(3)
    llm = BudgetedProvider(FakeLLM(["bad", "bad", '{"n": 1}', '{"n": 9}']), budget)
    obj, _ = generate_structured([llm], "p", Out, max_retries=2, timeout_sec=1)
    assert obj.n == 1 and budget.used == 3
    with pytest.raises(AllProvidersFailed, match="budget"):
        generate_structured([llm], "p", Out, max_retries=2, timeout_sec=1)
    assert budget.used == 3  # the refused call spent nothing and sent nothing


def test_the_budget_is_shared_between_providers_and_the_wrapper_keeps_the_name():
    budget = CallBudget(1)
    a = BudgetedProvider(FakeLLM([LLMError("down")], name="a"), budget)
    b = BudgetedProvider(FakeLLM(['{"n": 1}'], name="b"), budget)
    assert a.name == "a"
    with pytest.raises(AllProvidersFailed) as ei:
        generate_structured([a, b], "p", Out, max_retries=0, timeout_sec=1)
    assert "b:" in str(ei.value) and isinstance(LLMBudgetExceeded("x"), LLMError)


# ---------------- independent verifier ----------------


@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path)


def run_verify(store, providers, settings=S):
    fn = partial(
        verify, store=store, providers=providers, settings=settings, blocked_terms=blocked_terms_for(S)
    )
    return run_stage(store, JOB_ID, "verify", fn)


class Named:
    def __init__(self, name):
        self.name = name


def test_chain_excludes_the_writer_and_prefers_another_family():
    chain = independent_chain([Named("gemini:a"), Named("gemini:b"), Named("groq:x")], "gemini:a")
    assert [p.name for p in chain] == ["groq:x", "gemini:b"]
    assert independent_chain([Named("gemini:a")], "gemini:a") == []


def test_the_writer_is_never_asked_to_check_its_own_script(store):
    job = make_verify_job(store, lambda d: d["provenance"].update(llm_provider="writer-model"))
    writer = Verifier(job, name="writer-model")
    other = Verifier(job, name="groq:x")
    done = run_verify(store, [writer, other])
    assert writer.prompts == [] and other.prompts
    assert done.status is Status.VERIFIED
    assert done.checks.verifier_providers == ["groq:x"] and done.checks.verifier_independent is True


def test_only_the_writer_available_fails_closed_before_any_llm_call(store):
    job = make_verify_job(store, lambda d: d["provenance"].update(llm_provider="writer-model"))
    only = Verifier(job, name="writer-model")
    with pytest.raises(VerifierNotIndependent, match="no independent verifier"):
        run_verify(store, [only])
    assert only.prompts == []
    failed = store.load(JOB_ID)
    assert failed.status is Status.FAILED and failed.checks.claims_verified is False


def test_unknown_writer_cannot_prove_independence_so_it_fails_closed(store):
    job = make_verify_job(store, lambda d: d["provenance"].update(llm_provider=""))
    with pytest.raises(VerifierNotIndependent):
        run_verify(store, [Verifier(job, name="groq:x")])


def test_self_review_needs_the_explicit_setting_and_is_recorded_as_not_independent(store):
    job = make_verify_job(store, lambda d: d["provenance"].update(llm_provider="writer-model"))
    loose = S.model_copy(
        update={
            "verify": S.verify.model_copy(update={"require_independent_verifier": False, "llm_passes": 1})
        }
    )
    done = run_verify(store, [Verifier(job, name="writer-model")], loose)
    assert done.status is Status.VERIFIED
    assert done.checks.verifier_independent is False and done.checks.verifier_providers == ["writer-model"]


def test_a_failover_inside_the_independent_chain_is_recorded_by_name(store):
    job = make_verify_job(store, lambda d: d["provenance"].update(llm_provider="gemini:a"))
    dead = FakeLLM([LLMError("429")] * 20, name="groq:x")
    backup = Verifier(job, name="gemini:b")
    done = run_verify(store, [Verifier(job, name="gemini:a"), dead, backup])
    assert done.checks.verifier_providers == ["gemini:b"] and done.checks.verifier_independent is True
