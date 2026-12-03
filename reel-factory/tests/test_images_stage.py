"""The images stage: naming, caching, one provider per video, quota handling, prompt checks. No network."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import partial

import pytest

from media_fakes import FakeImage, jpeg_bytes, png_bytes, verified_job
from reelfactory.blocklist import blocked_terms_for
from reelfactory.imageprompt import compose_prompt, max_scene_prompt_chars
from reelfactory.models import Status, rerender, resume
from reelfactory.providers.image.base import ImageError, QuotaExhausted
from reelfactory.settings import get_settings
from reelfactory.stages.images import ImagesError, images, plan_images
from reelfactory.stages.runner import evolve, run_stage
from reelfactory.store import JobStore
from reelfactory.style import load_style
from reelfactory.synthetic import SAMPLE_ID

S = get_settings()
STYLE = load_style()
RETRY_AT = datetime(2026, 10, 15, tzinfo=UTC)


@pytest.fixture
def store(tmp_path):
    st = JobStore(tmp_path)
    verified_job(st)
    return st


def stage(providers, **kw):
    return partial(
        images,
        settings=kw.pop("settings", S),
        style=STYLE,
        providers=providers,
        skipped=kw.pop("skipped", []),
        blocked_terms=blocked_terms_for(S),
        **kw,
    )


def run(store, providers, **kw):
    return run_stage(store, SAMPLE_ID, "images", partial(stage(providers, **kw), store=store))


def files(store):
    return sorted(p.name for p in (store.asset_dir(SAMPLE_ID) / "images").glob("img_*.png"))


# ---------------- the happy path ----------------


def test_each_scene_gets_a_png_named_from_its_prompt_and_the_job_records_it(store):
    p = FakeImage("cf")
    job = run(store, [p])
    assert job.status is Status.VERIFIED  # images does not advance the status; assemble does
    assert len(p.calls) == 3 and len(files(store)) == 3
    for sa in job.assets.scenes:
        assert sa.image_file.startswith("images/img_") and sa.image_file.endswith(".png")
        assert sa.image_provider == "cf" and len(sa.image_sha256) == 64
        assert (store.asset_dir(SAMPLE_ID) / sa.image_file).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert job.provenance.image_provider == "cf"


def test_the_provider_gets_the_scene_prompt_plus_the_style_suffix(store):
    p = FakeImage()
    run(store, [p])
    scene_prompt = "a cracked ceramic bowl with golden seams, flat illustration"
    assert p.calls[0] == (f"{scene_prompt}, {STYLE.image_style_suffix}", 0)


def test_a_jpeg_from_the_provider_is_stored_as_png(store):
    job = run(store, [FakeImage(script=[jpeg_bytes(1), jpeg_bytes(2), jpeg_bytes(3)])])
    for sa in job.assets.scenes:
        assert (store.asset_dir(SAMPLE_ID) / sa.image_file).read_bytes()[:4] == b"\x89PNG"


def test_a_second_run_costs_nothing_and_changes_nothing(store):
    p = FakeImage()
    first = run(store, [p])
    assert run(store, [p]) == first and len(p.calls) == 3


def test_file_names_do_not_depend_on_the_provider(store, tmp_path):
    a, b = FakeImage("a"), FakeImage("b")
    run(store, [a])
    other = JobStore(tmp_path / "other")
    verified_job(other)
    run(other, [b])
    assert files(store) == files(other)


# ---------------- regen-scene ----------------


def test_regenerating_one_scene_requests_only_that_scene_with_a_different_prompt(store):
    p = FakeImage()
    first = run(store, [p])
    store.save(rerender(store.load(SAMPLE_ID), scene=2))
    p.calls.clear()
    again = run(store, [p])
    assert len(p.calls) == 1 and p.calls[0][1] == 1  # one request, variant 1
    assert STYLE.image_style_suffix in p.calls[0][0] and S.images.variant_hints[0] in p.calls[0][0]
    by_old = {s.scene_id: s.image_file for s in first.assets.scenes}
    by_new = {s.scene_id: s.image_file for s in again.assets.scenes}
    assert by_new[1] == by_old[1] and by_new[3] == by_old[3] and by_new[2] != by_old[2]


# ---------------- one provider per video ----------------


def test_a_failure_mid_job_fails_the_stage_and_never_uses_another_provider(store):
    primary = FakeImage("primary", script=[png_bytes(1), ImageError("boom")])
    backup = FakeImage("backup")
    with pytest.raises(ImageError, match="boom"):
        run(store, [primary, backup])
    assert backup.calls == []  # never mixed
    assert len(files(store)) == 1  # the first picture is kept
    job = store.load(SAMPLE_ID)
    assert job.status is Status.FAILED and job.failed_at_stage is Status.VERIFIED


def test_resuming_reuses_the_saved_pictures_and_requests_only_the_rest(store):
    primary = FakeImage("primary", script=[png_bytes(1), ImageError("boom")])
    with pytest.raises(ImageError):
        run(store, [primary])
    store.save(resume(store.load(SAMPLE_ID)))
    healthy = FakeImage("primary")
    job = run(store, [healthy])
    assert len(healthy.calls) == 2  # scenes 2 and 3 only
    assert {s.image_provider for s in job.assets.scenes} == {"primary"}


def test_a_fallback_is_allowed_only_for_the_first_picture_and_then_the_job_is_pinned(store):
    primary = FakeImage("primary", script=[ImageError("down")])
    backup = FakeImage("backup")
    job = run(store, [primary, backup])
    assert len(primary.calls) == 1 and len(backup.calls) == 3
    assert {s.image_provider for s in job.assets.scenes} == {"backup"}
    assert (store.asset_dir(SAMPLE_ID) / "images" / "PROVIDER").read_text() == "backup"


def test_a_pinned_provider_that_is_unavailable_blocks_the_job_instead_of_mixing(store):
    first = FakeImage("one", script=[png_bytes(1), ImageError("boom")])
    with pytest.raises(ImageError):
        run(store, [first])
    store.save(resume(store.load(SAMPLE_ID)))
    other = FakeImage("two")
    with pytest.raises(ImagesError, match="never mixed|not mixed|mixed"):
        run(store, [other], skipped=["one: disabled in config"])
    assert other.calls == []


# ---------------- quota ----------------


def test_a_daily_quota_failure_is_recorded_with_retry_after_and_costs_no_attempt(store):
    quota = QuotaExhausted("cf", RETRY_AT, "used up")
    with pytest.raises(QuotaExhausted):
        run(store, [FakeImage("cf", script=[quota])])
    job = store.load(SAMPLE_ID)
    assert job.status is Status.FAILED
    assert job.errors[-1].stage == "images" and job.errors[-1].retry_after == RETRY_AT
    assert "retry after 2026-10-15 00:00 UTC" in job.errors[-1].message
    assert job.attempts.get("images", 0) == 0  # not the code's fault: resume is not "used up"


def test_other_failures_do_use_an_attempt(store):
    with pytest.raises(ImageError):
        run(store, [FakeImage("cf", script=[ImageError("boom")])])
    assert store.load(SAMPLE_ID).attempts["images"] == 1


def test_when_every_provider_is_out_of_quota_the_typed_error_is_kept(store):
    early = QuotaExhausted("a", datetime(2026, 10, 15, tzinfo=UTC))
    late = QuotaExhausted("b", datetime(2026, 10, 16, tzinfo=UTC))
    with pytest.raises(QuotaExhausted) as ei:
        run(store, [FakeImage("a", script=[early]), FakeImage("b", script=[late])])
    assert ei.value.retry_after == datetime(2026, 10, 16, tzinfo=UTC)  # nothing works before the later reset


def test_quota_out_on_the_first_provider_falls_back_before_any_picture_exists(store):
    quota = QuotaExhausted("a", RETRY_AT)
    backup = FakeImage("b")
    job = run(store, [FakeImage("a", script=[quota]), backup])
    assert {s.image_provider for s in job.assets.scenes} == {"b"}


# ---------------- junk replies ----------------


def test_a_junk_reply_is_asked_again_and_leaves_no_partial_file(store):
    p = FakeImage(script=[b"<html>error page</html>", png_bytes(1)])
    job = run(store, [p])
    assert len(p.calls) == 4 and len(job.assets.scenes) == 3  # 1 junk + 3 pictures
    assert not list((store.asset_dir(SAMPLE_ID) / "images").glob("*.tmp"))


def test_junk_every_time_fails_after_the_configured_retries_and_writes_nothing(store):
    junk = b"not an image at all"
    n = 1 + S.images.invalid_retries
    p = FakeImage(script=[junk] * n)
    with pytest.raises(ImageError, match="unusable pictures"):
        run(store, [p])
    assert len(p.calls) == n and files(store) == []


def test_a_damaged_saved_picture_is_replaced_not_trusted(store):
    p = FakeImage()
    first = run(store, [p])
    victim = store.asset_dir(SAMPLE_ID) / first.assets.scenes[0].image_file
    victim.write_bytes(b"truncated")
    p.calls.clear()
    run(store, [p])
    assert len(p.calls) == 1  # only the damaged one is requested again
    assert victim.read_bytes()[:4] == b"\x89PNG"


# ---------------- prompts are checked BEFORE any request ----------------


def with_prompt(store, prompt):
    job = store.load(SAMPLE_ID)
    data = job.script.model_dump()  # type: ignore[union-attr]
    data["scenes"][0]["image_prompt"] = prompt
    # edit the script directly (the digest is not re-checked by `images`, which verify already gated)
    return job.model_copy(update={"script": type(job.script)(**data)})


def test_a_capitalized_prompt_is_refused_before_any_request(store):
    p = FakeImage()
    job = with_prompt(store, "a statue of Napoleon")
    with pytest.raises(ImagesError, match="capitalized"):
        images(job, store=store, settings=S, style=STYLE, providers=[p], blocked_terms=blocked_terms_for(S))
    assert p.calls == []


def test_a_blocked_term_is_refused_before_any_request(store):
    p = FakeImage()
    job = with_prompt(store, "a cartoon about mickey mouse")
    with pytest.raises(ImagesError, match="blocked terms"):
        images(job, store=store, settings=S, style=STYLE, providers=[p], blocked_terms=blocked_terms_for(S))
    assert p.calls == []


def test_prompt_plus_style_suffix_must_fit_the_2048_character_limit(store):
    limit, hints = S.images.max_prompt_chars, S.images.variant_hints
    suffix = STYLE.image_style_suffix
    assert limit == 2048
    cap = max_scene_prompt_chars(limit, suffix, hints)
    longest = hints.index(max(hints, key=len)) + 1  # the variant number that uses the longest hint

    def final_length(scene_prompt: str, variant: int) -> int:
        return len(compose_prompt(scene_prompt, suffix, variant, hints))

    at_cap = "a " + "x" * (cap - 2)
    assert len(at_cap) == cap
    # fits, even when regenerated with the longest hint
    assert final_length(at_cap, 0) <= limit and final_length(at_cap, longest) <= limit
    assert final_length(at_cap + "x", longest) > limit  # one character more can overflow


def test_the_images_stage_refuses_an_overlong_prompt_without_spending_quota(store):
    p = FakeImage()
    cap = max_scene_prompt_chars(S.images.max_prompt_chars, STYLE.image_style_suffix, S.images.variant_hints)
    job = with_prompt(store, "a " + "x" * (cap + 50))
    with pytest.raises(ImagesError, match="limit"):
        images(job, store=store, settings=S, style=STYLE, providers=[p], blocked_terms=blocked_terms_for(S))
    assert p.calls == []


def test_plan_images_is_pure_and_names_are_stable(store):
    job = store.load(SAMPLE_ID)
    one = plan_images(job, S, STYLE, blocked_terms_for(S))
    two = plan_images(job, S, STYLE, blocked_terms_for(S))
    assert one == two and len({p.rel for p in one}) == 3
    bumped = evolve(job, image_variants={2: 1})
    assert plan_images(bumped, S, STYLE, blocked_terms_for(S))[1].rel != one[1].rel


# ---------------- misc ----------------


def test_no_provider_means_a_clear_error_listing_why(store):
    with pytest.raises(ImagesError, match="cloudflare: CLOUDFLARE_ACCOUNT_ID"):
        run(
            store, [], skipped=["cloudflare: CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN must both be set"]
        )


def test_images_needs_a_verified_job(tmp_path):
    st = JobStore(tmp_path)
    job = verified_job(st)
    queued = job.model_copy(update={"status": Status.SCRIPTED})
    with pytest.raises(RuntimeError, match="verified"):
        images(queued, store=st, settings=S, style=STYLE, providers=[], blocked_terms=[])
