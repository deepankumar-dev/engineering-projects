import json

import httpx
import pytest
from pydantic import BaseModel

from helpers import FakeLLM
from reelfactory.providers.llm.base import AllProvidersFailed, LLMError, generate_structured
from reelfactory.providers.llm.gemini import GeminiProvider


class Out(BaseModel):
    n: int


def gen(providers, **kw):
    return generate_structured(
        providers, "PROMPT", Out, max_retries=kw.pop("max_retries", 2), timeout_sec=5, **kw
    )


def test_returns_object_and_provider_name():
    obj, name = gen([FakeLLM(['{"n": 1}'], name="a")])
    assert obj.n == 1 and name == "a"


def test_schema_is_appended_to_prompt():
    p = FakeLLM(['{"n": 1}'])
    gen([p])
    assert p.prompts[0].startswith("PROMPT") and "JSON Schema" in p.prompts[0]


def test_code_fence_is_stripped():
    assert gen([FakeLLM(['```json\n{"n": 7}\n```'])])[0].n == 7


def test_invalid_json_retried_with_feedback_then_succeeds():
    p = FakeLLM(["not json", '{"n": "x"}', '{"n": 3}'])
    obj, _ = gen([p])
    assert obj.n == 3 and len(p.prompts) == 3
    assert "rejected" in p.prompts[1] and "Invalid JSON" in p.prompts[1]
    assert "n:" in p.prompts[2]  # the schema error names the field


def test_at_most_max_retries_then_gives_up():
    p = FakeLLM(["bad"] * 10)
    with pytest.raises(AllProvidersFailed):
        gen([p], max_retries=2)
    assert len(p.prompts) == 3  # 1 try + 2 retries


def test_zero_retries_means_one_call():
    p = FakeLLM(["bad"] * 5)
    with pytest.raises(AllProvidersFailed):
        gen([p], max_retries=0)
    assert len(p.prompts) == 1


def test_provider_error_falls_through_to_next_provider():
    a = FakeLLM([LLMError("HTTP 429")], name="a")
    b = FakeLLM(['{"n": 2}'], name="b")
    obj, name = gen([a, b])
    assert (obj.n, name) == (2, "b") and len(a.prompts) == 1  # no retries on a provider error


def test_exhausting_invalid_answers_also_falls_through():
    a, b = FakeLLM(["bad"] * 3, name="a"), FakeLLM(['{"n": 5}'], name="b")
    assert gen([a, b])[1] == "b"


def test_check_failure_is_retried_with_its_message():
    def check(o: Out) -> None:
        if o.n < 10:
            raise ValueError("n must be at least 10")

    p = FakeLLM(['{"n": 1}', '{"n": 11}'])
    obj, _ = gen([p], check=check)
    assert obj.n == 11 and "n must be at least 10" in p.prompts[1]


def test_all_failed_details_list_every_attempt():
    with pytest.raises(AllProvidersFailed) as ei:
        gen([FakeLLM([LLMError("down")], name="a"), FakeLLM(["bad"] * 3, name="b")])
    text = str(ei.value)
    assert "a: down" in text and "b attempt 3" in text


# --- Gemini adapter, with a mock HTTP transport ---


def provider(handler, key="SECRET-KEY", sleeps=None):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    # never really sleep in tests; record the waits so they can be asserted
    record = sleeps if sleeps is not None else []
    return GeminiProvider(model="m", api_key=key, client=client, sleep=record.append)


def test_gemini_success_and_key_in_header_not_url():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["key"] = str(req.url), req.headers.get("x-goog-api-key")
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"n": 1}'}]}}]})

    assert provider(handler).generate("hi", 5) == '{"n": 1}'
    assert seen["key"] == "SECRET-KEY" and "SECRET-KEY" not in seen["url"]
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json"


@pytest.mark.parametrize("status", [429, 500, 503])
def test_gemini_quota_and_server_errors_are_provider_errors(status):
    with pytest.raises(LLMError, match=str(status)):
        provider(lambda r: httpx.Response(status)).generate("hi", 5)


def test_gemini_error_never_contains_the_key():
    with pytest.raises(LLMError) as ei:
        provider(lambda r: httpx.Response(403, text="bad key SECRET-KEY")).generate("hi", 5)
    assert "SECRET-KEY" not in str(ei.value)


def test_gemini_error_includes_googles_reason_but_not_the_key():
    body = {"error": {"code": 503, "status": "UNAVAILABLE", "message": "overloaded SECRET-KEY"}}
    with pytest.raises(LLMError) as ei:
        provider(lambda r: httpx.Response(503, json=body)).generate("hi", 5)
    text = str(ei.value)
    assert "UNAVAILABLE" in text and "overloaded" in text and "SECRET-KEY" not in text


def test_gemini_blocked_response_is_a_provider_error():
    with pytest.raises(LLMError, match="no usable text"):
        provider(lambda r: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})).generate(
            "hi", 5
        )


def test_gemini_timeout_is_a_provider_error():
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(LLMError, match="ReadTimeout"):
        provider(handler).generate("hi", 5)


def chain_for(providers, monkeypatch):
    from reelfactory.providers.llm import build_providers
    from reelfactory.settings import get_settings

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    s = get_settings().model_copy(deep=True)  # never mutate the cached settings
    s.llm.providers = providers
    return build_providers(s)


def test_chain_builds_a_second_gemini_model_as_fallback(monkeypatch):
    chain = chain_for(["gemini", "gemini:other-model"], monkeypatch)
    assert [p.name for p in chain] == ["gemini:" + chain[0]._model, "gemini:other-model"]  # type: ignore[attr-defined]


def test_chain_rejects_unknown_provider_and_repeated_model(monkeypatch):
    with pytest.raises(LLMError, match="unknown"):
        chain_for(["gemini", "openai"], monkeypatch)
    with pytest.raises(LLMError, match="repeats"):
        chain_for(["gemini", "gemini"], monkeypatch)


def test_overloaded_first_model_falls_back_to_the_second():
    ok = {"candidates": [{"content": {"parts": [{"text": '{"n": 1}'}]}}]}
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        if "model-a" in str(req.url):
            return httpx.Response(503, json={"error": {"status": "UNAVAILABLE", "message": "high demand"}})
        return httpx.Response(200, json=ok)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    a = GeminiProvider(model="model-a", api_key="k", client=client, sleep=lambda s: None)
    b = GeminiProvider(model="model-b", api_key="k", client=client, sleep=lambda s: None)
    obj, used = gen([a, b])
    assert obj.n == 1 and used == "gemini:model-b"
    assert sum("model-a" in u for u in seen) == 3  # a was retried before giving up


def test_gemini_requires_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        GeminiProvider(model="m")


# --- backoff on 429 / 5xx ---

OK = {"candidates": [{"content": {"parts": [{"text": '{"n": 1}'}]}}]}


def flaky(*responses):
    """Handler that returns the given responses in order and counts calls."""
    calls = []

    def handler(req):
        calls.append(req)
        return responses[min(len(calls) - 1, len(responses) - 1)]

    handler.calls = calls
    return handler


def test_429_with_retry_after_waits_that_long_then_succeeds():
    h = flaky(httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=OK))
    waits = []
    assert provider(h, sleeps=waits).generate("hi", 5) == '{"n": 1}'
    assert waits == [7.0] and len(h.calls) == 2


def test_503_without_header_uses_exponential_backoff():
    h = flaky(httpx.Response(503), httpx.Response(503), httpx.Response(200, json=OK))
    waits = []
    assert provider(h, sleeps=waits).generate("hi", 5) == '{"n": 1}'
    assert waits == [2.0, 4.0]


def test_gives_up_after_three_tries_with_a_provider_error():
    h = flaky(httpx.Response(429))
    waits = []
    with pytest.raises(LLMError, match="429.*after 3 tries"):
        provider(h, sleeps=waits).generate("hi", 5)
    assert len(h.calls) == 3 and len(waits) == 2  # no pointless wait after the last try


def test_retry_after_is_capped_at_60_seconds():
    h = flaky(httpx.Response(429, headers={"Retry-After": "3600"}), httpx.Response(200, json=OK))
    waits = []
    provider(h, sleeps=waits).generate("hi", 5)
    assert waits == [60.0]


def test_unparseable_retry_after_falls_back_to_exponential():
    h = flaky(
        httpx.Response(429, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}),
        httpx.Response(200, json=OK),
    )
    waits = []
    provider(h, sleeps=waits).generate("hi", 5)
    assert waits == [2.0]


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_client_errors_are_not_retried(status):
    h = flaky(httpx.Response(status))
    waits = []
    with pytest.raises(LLMError):
        provider(h, sleeps=waits).generate("hi", 5)
    assert len(h.calls) == 1 and waits == []


def test_a_recovered_429_never_reaches_the_fallback_chain():
    # end to end through generate_structured: one 429 then success -> same provider answers
    h = flaky(httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(200, json=OK))
    obj, name = gen([provider(h)])
    assert obj.n == 1 and name == "gemini:m"
