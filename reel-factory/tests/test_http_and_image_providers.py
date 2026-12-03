"""Shared backoff, the Cloudflare and Pollinations adapters, the provider builder. Mock transports only."""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest

from media_fakes import png_bytes
from reelfactory.providers.http import MAX_TRIES, send_with_backoff
from reelfactory.providers.image import build_image_providers
from reelfactory.providers.image.base import ImageError, QuotaExhausted, next_utc_midnight
from reelfactory.providers.image.cloudflare import CloudflareImageProvider
from reelfactory.providers.image.pollinations import PollinationsImageProvider
from reelfactory.settings import get_settings

# ======================= shared backoff =======================


def sequence(*responses: httpx.Response):
    calls: list[int] = []

    def send() -> httpx.Response:
        calls.append(1)
        return responses[min(len(calls), len(responses)) - 1]

    return send, calls


def test_backoff_retries_a_rate_limit_then_succeeds_and_waits_between():
    send, calls = sequence(httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(200))
    waits: list[float] = []
    assert send_with_backoff(send, sleep=waits.append).status_code == 200
    assert len(calls) == 2 and waits == [7.0]


def test_backoff_gives_up_after_max_tries_and_returns_the_last_response():
    send, calls = sequence(httpx.Response(503))
    waits: list[float] = []
    assert send_with_backoff(send, sleep=waits.append).status_code == 503
    assert len(calls) == MAX_TRIES and waits == [2.0, 4.0]


def test_a_quota_response_comes_back_at_once_without_waiting():
    send, calls = sequence(httpx.Response(429, text="daily quota"))
    waits: list[float] = []
    resp = send_with_backoff(send, sleep=waits.append, is_quota=lambda r: "quota" in r.text)
    assert resp.status_code == 429 and len(calls) == 1 and waits == []


def test_a_client_error_is_not_retried_and_transport_errors_propagate():
    send, calls = sequence(httpx.Response(401))
    assert send_with_backoff(send, sleep=lambda s: None).status_code == 401 and len(calls) == 1

    def boom() -> httpx.Response:
        raise httpx.ConnectError("down")

    with pytest.raises(httpx.ConnectError):
        send_with_backoff(boom, sleep=lambda s: None)


# ======================= next_utc_midnight =======================


def test_next_utc_midnight_is_strictly_after_now_in_utc():
    assert next_utc_midnight(datetime(2026, 10, 14, 23, 59, 59, tzinfo=UTC)) == datetime(
        2026, 10, 15, tzinfo=UTC
    )
    assert next_utc_midnight(datetime(2026, 10, 15, 0, 0, 0, tzinfo=UTC)) == datetime(
        2026, 10, 16, tzinfo=UTC
    )
    # 01:30 on the 15th in UTC+5:30 is 20:00 on the 14th UTC -> the next reset is 00:00 on the 15th UTC
    ist = timezone(timedelta(hours=5, minutes=30))
    assert next_utc_midnight(datetime(2026, 10, 15, 1, 30, tzinfo=ist)) == datetime(2026, 10, 15, tzinfo=UTC)


# ======================= Cloudflare =======================

TOKEN = "cf-secret-token-123"
ACCOUNT = "acc123"
MODEL = "@cf/black-forest-labs/flux-1-schnell"
MARKERS = ["daily free allocation", "4006"]
B64 = base64.b64encode(png_bytes()).decode()
NOW = datetime(2026, 10, 14, 15, 0, tzinfo=UTC)


def cloudflare(handler, waits=None, **kw):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return CloudflareImageProvider(
        model=MODEL,
        steps=4,
        quota_markers=MARKERS,
        timeout_sec=5,
        account_id=ACCOUNT,
        api_token=TOKEN,
        client=client,
        sleep=(waits if waits is not None else []).append,
        now=lambda: NOW,
        **kw,
    )


def test_cloudflare_sends_only_prompt_and_steps_to_the_documented_url_with_a_bearer_token():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(url=str(req.url), auth=req.headers["authorization"], body=req.read())
        return httpx.Response(200, json={"image": B64})

    p = cloudflare(handler)
    assert p.generate("a robed scholar, flat vector illustration", variant=0) == png_bytes()
    assert seen["url"] == f"https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/run/{MODEL}"
    assert seen["auth"] == f"Bearer {TOKEN}" and TOKEN not in seen["url"]
    import json

    assert json.loads(seen["body"]) == {"prompt": "a robed scholar, flat vector illustration", "steps": 4}


def test_cloudflare_reads_both_reply_shapes_and_reports_which_one_it_saw():
    top = cloudflare(lambda r: httpx.Response(200, json={"image": B64}))
    top.generate("x", variant=0)
    assert top.last_response_shape == "top-level image"

    wrapped = cloudflare(lambda r: httpx.Response(200, json={"result": {"image": B64}, "success": True}))
    assert wrapped.generate("x", variant=0) == png_bytes()
    assert wrapped.last_response_shape == "result.image"

    raw = cloudflare(
        lambda r: httpx.Response(200, content=b"\x89PNGfake", headers={"content-type": "image/png"})
    )
    assert raw.generate("x", variant=0) == b"\x89PNGfake" and raw.last_response_shape == "raw image bytes"


@pytest.mark.parametrize(
    "reply",
    [
        httpx.Response(200, json={"nothing": 1}),
        httpx.Response(200, json={"image": "!!!not base64!!!"}),
        httpx.Response(200, json={"success": False, "errors": [{"code": 5000, "message": "boom"}]}),
        httpx.Response(200, text="<html>oops</html>"),
        httpx.Response(200, json=["a", "list"]),
    ],
)
def test_cloudflare_rejects_replies_without_a_usable_picture(reply):
    with pytest.raises(ImageError):
        cloudflare(lambda r: reply).generate("x", variant=0)


def test_cloudflare_daily_quota_fails_at_once_with_retry_after_utc_midnight_and_no_backoff():
    calls, waits = [], []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        body = {"errors": [{"code": 4006, "message": "you have used up your daily free allocation"}]}
        return httpx.Response(429, json=body)

    with pytest.raises(QuotaExhausted) as ei:
        cloudflare(handler, waits).generate("x", variant=0)
    assert len(calls) == 1 and waits == []  # no retry, no sleeping
    assert ei.value.retry_after == datetime(2026, 10, 15, tzinfo=UTC)
    assert "retry after 2026-10-15 00:00 UTC" in str(ei.value) and ei.value.free_retry is True


def test_cloudflare_plain_rate_limit_uses_backoff_then_fails_as_a_normal_error():
    calls, waits = [], []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, json={"errors": [{"code": 1, "message": "slow down"}]})

    with pytest.raises(ImageError) as ei:
        cloudflare(handler, waits).generate("x", variant=0)
    assert not isinstance(ei.value, QuotaExhausted)
    assert len(calls) == MAX_TRIES and waits == [2.0, 4.0]


def test_cloudflare_recovers_from_one_server_error():
    replies = [httpx.Response(503), httpx.Response(200, json={"image": B64})]
    p = cloudflare(lambda r: replies.pop(0))
    assert p.generate("x", variant=0) == png_bytes()


def test_cloudflare_auth_error_is_reported_with_the_reason_but_never_the_token():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"errors": [{"code": 10000, "message": f"bad token {TOKEN}"}]})

    with pytest.raises(ImageError) as ei:
        cloudflare(handler).generate("x", variant=0)
    text = str(ei.value)
    assert "403" in text and "bad token" in text and TOKEN not in text


def test_cloudflare_needs_both_credentials_and_a_plain_account_id(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    common = {"model": MODEL, "steps": 4, "quota_markers": MARKERS, "timeout_sec": 5}
    with pytest.raises(ImageError, match="CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN"):
        CloudflareImageProvider(**common)
    with pytest.raises(ImageError, match="unexpected characters"):
        CloudflareImageProvider(**common, account_id="a/../b", api_token="t")


def test_cloudflare_transport_error_names_the_type_only():
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(ImageError, match="ReadTimeout"):
        cloudflare(handler).generate("x", variant=0)


# ======================= Pollinations =======================


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.slept.append(s)
        self.now += s


def pollinations(handler, clock: Clock | None = None):
    clock = clock or Clock()
    return PollinationsImageProvider(
        base_url="https://image.pollinations.ai/prompt",
        width=1024,
        height=1024,
        min_interval_sec=15.0,
        timeout_sec=5,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=clock.sleep,
        clock=clock.time,
    ), clock


def test_pollinations_requests_width_and_height_and_encodes_the_prompt():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = req.url
        return httpx.Response(200, content=png_bytes(), headers={"content-type": "image/png"})

    p, _ = pollinations(handler)
    assert p.generate("a robed scholar / at a desk?", variant=0) == png_bytes()
    assert seen["url"].params["width"] == "1024" and seen["url"].params["height"] == "1024"
    assert "a%20robed%20scholar%20%2F%20at%20a%20desk%3F" in str(seen["url"])


def test_pollinations_waits_out_the_15_second_anonymous_throttle_between_requests():
    handler = lambda r: httpx.Response(200, content=b"x", headers={"content-type": "image/png"})  # noqa: E731
    p, clock = pollinations(handler)
    p.generate("one", variant=0)
    assert clock.slept == []  # the first request is immediate
    clock.now += 4.0
    p.generate("two", variant=0)
    assert clock.slept == [pytest.approx(11.0)]  # 15 s since the previous request, 4 s already passed


def test_pollinations_rate_limit_is_retried_with_the_throttle_honoured_each_time():
    replies = [httpx.Response(429), httpx.Response(200, content=b"x", headers={"content-type": "image/jpeg"})]
    p, clock = pollinations(lambda r: replies.pop(0))
    assert p.generate("x", variant=0) == b"x"
    assert len(clock.slept) == 2  # the Retry-After style backoff wait, then the 15 s throttle wait


def test_pollinations_rejects_replies_that_are_not_images():
    p, _ = pollinations(lambda r: httpx.Response(200, text="<html>rate limited</html>"))
    with pytest.raises(ImageError, match="not an image"):
        p.generate("x", variant=0)
    p2, _ = pollinations(lambda r: httpx.Response(500))
    with pytest.raises(ImageError, match="500"):
        p2.generate("x", variant=0)


# ======================= building the chain from config =======================


def test_default_config_enables_cloudflare_only_and_pollinations_is_off(monkeypatch):
    s = get_settings()
    assert s.images.cloudflare.enabled is True and s.images.pollinations.enabled is False
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acc")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok")
    providers, skipped = build_image_providers(s)
    assert [p.name for p in providers] == [f"cloudflare:{s.images.cloudflare.model}"]
    assert any(x.startswith("pollinations: disabled") for x in skipped)


def test_missing_cloudflare_credentials_are_reported_not_hidden(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    providers, skipped = build_image_providers(get_settings())
    assert providers == [] and any("CLOUDFLARE_ACCOUNT_ID" in x for x in skipped)


def test_pollinations_is_built_only_when_enabled_and_unknown_names_are_errors(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    s = get_settings().model_copy(deep=True)
    s.images.pollinations.enabled = True
    providers, _ = build_image_providers(s)
    assert [p.name for p in providers] == ["pollinations"]
    s.images.providers = ["dalle"]
    with pytest.raises(ImageError, match="unknown image provider"):
        build_image_providers(s)
