"""Assets restructure, the 'rendered' completeness rule, review/approval binding and re-rendering."""

import pytest
from pydantic import ValidationError

from reelfactory.models import (
    Assets,
    Job,
    Review,
    Status,
    is_allowed_transition,
    is_approved,
    rerender,
    resume,
)
from reelfactory.store import IllegalTransition, JobStore


def J(d):
    return Job.model_validate(d)


def approved(d):
    """Add a matching approval to a rendered job dict."""
    d["review"] = {
        "approved_video_sha256": d["assets"]["video_sha256"],
        "approved_content_sha256": d["checks"]["content_sha256"],
        "approved_at": "2026-10-14T13:00:00+00:00",
    }
    return d


# ---------- 'rendered' means a complete, measured render ----------


def test_the_fully_rendered_sample_is_valid(sample):
    assert J(sample).assets.video_probe.width == 1080


@pytest.mark.parametrize(
    ("field", "value", "needle"),
    [
        ("video", "", "assets.video"),
        ("video_sha256", "", "assets.video_sha256"),
        ("captions_file", "", "assets.captions_file"),
        ("video_probe", None, "assets.video_probe"),
        ("hook_audio_file", "", "hook audio"),
        ("hook_audio_duration_sec", 0, "hook audio"),
    ],
)
def test_rendered_requires_every_part(sample, field, value, needle):
    sample["status"] = "rendered"
    sample["assets"][field] = value
    with pytest.raises(ValidationError, match=needle):
        J(sample)


def test_rendered_requires_assets_for_every_script_scene(sample):
    sample["status"] = "rendered"
    sample["assets"]["scenes"] = sample["assets"]["scenes"][:1]
    with pytest.raises(ValidationError, match=r"assets\.scenes for scenes \[1, 2\] \(have \[1\]\)"):
        J(sample)


def test_rendered_requires_each_scene_to_have_image_and_measured_audio(sample):
    sample["assets"]["scenes"][1]["audio_duration_sec"] = 0
    with pytest.raises(ValidationError, match="scene 2 image/audio"):
        J(sample)


def test_partial_assets_are_fine_while_verified(job_at):
    """images/voice fill assets scene by scene before assemble runs."""
    d = job_at("verified")
    d["assets"] = {"scenes": [{"scene_id": 1, "image_file": "images/a.png"}]}
    assert J(d).status is Status.VERIFIED


def test_duplicate_scene_assets_rejected(sample):
    sample["assets"]["scenes"][1]["scene_id"] = 1
    with pytest.raises(ValidationError, match="duplicate scene ids"):
        J(sample)


@pytest.mark.parametrize("bad", ["../x.png", "/etc/x.png", r"C:\x.png", "a/../../b.png"])
def test_asset_paths_must_be_plain_relative(sample, bad):
    sample["assets"]["scenes"][0]["image_file"] = bad
    with pytest.raises(ValidationError, match="plain relative path"):
        J(sample)


@pytest.mark.parametrize("field", ["video", "captions_file", "hook_audio_file", "preview_file"])
def test_every_asset_path_field_is_checked(sample, field):
    sample["assets"][field] = "../escape"
    with pytest.raises(ValidationError, match="plain relative path"):
        J(sample)


def test_image_hash_must_be_hex(sample):
    sample["assets"]["scenes"][0]["image_sha256"] = "not-a-hash"
    with pytest.raises(ValidationError, match="64 lowercase hex"):
        J(sample)


def test_hook_is_short_enough_to_speak(sample):
    sample["script"]["hook"] = "x" * 141
    with pytest.raises(ValidationError, match="140"):
        J(sample)


# ---------- review / approval ----------


def test_matching_approval_is_valid_and_recognised(sample):
    job = J(approved(sample))
    assert is_approved(job)


def test_no_review_means_not_approved(sample):
    assert not is_approved(J(sample))


def test_partial_review_rejected(sample):
    sample["review"] = {"approved_video_sha256": sample["assets"]["video_sha256"]}
    with pytest.raises(ValidationError, match="together"):
        J(sample)


def test_approval_goes_stale_when_the_video_changes(sample):
    approved(sample)
    sample["assets"]["video_sha256"] = "d" * 64  # a re-render produced a different file
    with pytest.raises(ValidationError, match="approval is stale"):
        J(sample)


def test_approval_goes_stale_when_the_verified_content_changes(sample):
    approved(sample)
    sample["checks"]["content_sha256"] = "e" * 64
    with pytest.raises(ValidationError, match="approval is stale"):
        J(sample)


def test_an_approval_cannot_exist_before_there_is_a_video(job_at):
    d = job_at("verified")
    d["review"] = {
        "approved_video_sha256": "a" * 64,
        "approved_content_sha256": d["checks"]["content_sha256"],
        "approved_at": "2026-10-14T13:00:00+00:00",
    }
    with pytest.raises(ValidationError, match="approval is stale"):
        J(d)


# ---------- rerender / regen-scene ----------


def test_rerender_clears_assets_approval_and_providers(job_at):
    job = J(approved(job_at("rendered")))
    out = rerender(job)
    assert out.status is Status.VERIFIED
    assert out.assets == Assets() and out.review == Review() and not is_approved(out)
    assert out.provenance.image_provider == "" and out.provenance.tts_provider == ""
    assert out.provenance.llm_provider == "gemini"  # earlier stages untouched
    assert out.script == job.script and out.checks == job.checks  # verified content is untouched


def test_rerender_a_scene_bumps_only_that_scenes_variant(job_at):
    job = J(job_at("rendered"))
    once = rerender(job, scene=2)
    assert once.image_variants == {2: 1}
    twice = rerender(once, scene=2)
    assert twice.image_variants == {2: 2}
    both = rerender(twice, scene=1)
    assert both.image_variants == {1: 1, 2: 2}


def test_rerender_unknown_scene_rejected(job_at):
    with pytest.raises(ValueError, match="scene 9 does not exist"):
        rerender(J(job_at("rendered")), scene=9)


@pytest.mark.parametrize("status", ["queued", "scripted", "published"])
def test_rerender_only_for_verified_or_rendered(job_at, status):
    with pytest.raises(ValueError, match="only verified or rendered"):
        rerender(J(job_at(status)))


def test_rendered_to_verified_is_the_one_allowed_step_back(job_at):
    rendered = J(job_at("rendered"))
    assert is_allowed_transition(rendered, rerender(rendered))
    assert not is_allowed_transition(rendered, J(job_at("scripted")))
    assert not is_allowed_transition(J(job_at("verified")), J(job_at("scripted")))


def test_store_accepts_a_rerender_but_still_refuses_other_regressions(tmp_path, job_at):
    store = JobStore(tmp_path)
    rendered = J(approved(job_at("rendered")))
    store.save(rendered)
    store.save(rerender(rendered, scene=1))  # allowed
    assert store.load(rendered.job_id).status is Status.VERIFIED
    with pytest.raises(IllegalTransition):
        store.save(J(job_at("scripted")))


def test_published_jobs_cannot_be_rerendered_or_regressed(tmp_path, job_at):
    store = JobStore(tmp_path)
    published = J(job_at("published"))
    store.save(published)
    with pytest.raises(IllegalTransition):
        store.save(J(job_at("verified")))


def test_resume_clears_assets_and_review_but_keeps_image_variants(job_at):
    d = job_at("failed", failed_at="verified")
    d["assets"] = {"scenes": [{"scene_id": 1, "image_file": "images/x.png"}]}
    d["image_variants"] = {"2": 1}
    resumed = resume(J(d))
    assert resumed.assets == Assets() and resumed.review == Review()
    assert resumed.image_variants == {2: 1}  # an operator decision, not a stage output


def test_resume_of_a_failed_publish_keeps_the_render_and_its_matching_approval(job_at):
    """A job that failed AFTER rendering (e.g. while publishing) resumes at 'rendered' with the render
    intact. Its approval still matches that exact video, so it is still valid."""
    resumed = resume(J(approved(job_at("failed", failed_at="rendered"))))
    assert resumed.status is Status.RENDERED and is_approved(resumed)
