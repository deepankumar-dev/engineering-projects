"""Pure rules: is_allowed_transition and resume need no store or files."""

import pytest
from pydantic import ValidationError

from reelfactory.models import Job, Post, Script, Status, content_digest, is_allowed_transition, resume


def J(d):
    return Job.model_validate(d)


def test_pure_rule(job_at):
    assert is_allowed_transition(J(job_at("queued")), J(job_at("researched")))
    assert not is_allowed_transition(J(job_at("queued")), J(job_at("rendered")))
    assert not is_allowed_transition(J(job_at("verified")), J(job_at("scripted")))


def test_resume_clears_downstream_and_returns_to_failed_stage(job_at):
    # verify stage failed; later-stage leftovers must not survive the retry
    d = job_at("failed", failed_at="scripted")
    d["assets"] = {"scenes": [{"scene_id": 1, "image_file": "images/x.png"}]}
    d["checks"] = {"unsupported_claims": ["x"]}
    job = resume(J(d))
    assert job.status is Status.SCRIPTED and job.failed_at_stage is None
    assert job.script is not None  # earlier stages kept
    assert job.assets.scenes == [] and job.checks.unsupported_claims == []


def test_resume_to_researched_keeps_facts(job_at):
    job = resume(J(job_at("failed", failed_at="researched")))
    assert job.status is Status.RESEARCHED and job.script is None and job.facts


def test_resume_requires_failed_job(job_at):
    with pytest.raises(ValueError, match="only failed jobs"):
        resume(J(job_at("scripted")))


def test_resume_keeps_media_id(sample):
    sample.update(status="failed", failed_at_stage="rendered")
    sample["publish"] = {"media_id": "123"}
    assert resume(J(sample)).publish.media_id == "123"


def test_failed_requires_failed_at_stage(job_at):
    d = job_at("failed", failed_at="scripted")
    d["failed_at_stage"] = None
    with pytest.raises(ValidationError, match="failed_at_stage"):
        J(d)


def test_failed_at_stage_only_when_failed(job_at):
    d = job_at("scripted")
    d["failed_at_stage"] = "scripted"
    with pytest.raises(ValidationError, match="only be set when status is 'failed'"):
        J(d)


def test_verified_bound_to_script_hash(sample):
    sample["script"]["hook"] = "A different hook, edited after verification"
    with pytest.raises(ValidationError, match="changed after verification"):
        J(sample)


def test_verified_bound_to_post_too(sample):
    # the caption is published, so editing it after verify must invalidate the check
    sample["post"]["caption"] = "Kintsugi was invented in 1900 and costs $5 million."
    with pytest.raises(ValidationError, match="changed after verification"):
        J(sample)


def test_digest_is_canonical(sample):
    s, p = Script.model_validate(sample["script"]), Post.model_validate(sample["post"])
    # same content built with a different key order hashes identically
    s2 = Script.model_validate(dict(reversed(list(sample["script"].items()))))
    assert content_digest(s, p) == content_digest(s2, p)
    assert content_digest(s, p) == sample["checks"]["content_sha256"]


def test_stale_verified_flag_rejected_below_verified(job_at):
    d = job_at("researched")
    d["checks"] = {"claims_verified": True}
    with pytest.raises(ValidationError, match="stale"):
        J(d)


def test_stale_script_rejected_at_researched(job_at, sample):
    d = job_at("researched")
    d["script"], d["post"] = sample["script"], sample["post"]
    with pytest.raises(ValidationError, match="stale"):
        J(d)


def test_resume_to_queued_clears_research_topic_fields(job_at):
    d = job_at("failed", failed_at="queued")
    d["topic"].update(source_text_file="x.txt", source_sha256="b" * 64)  # partial research output
    job = resume(J(d))
    assert job.status is Status.QUEUED
    assert job.topic.source_text_file == "" and job.topic.source_sha256 == ""
    assert job.topic.retrieved_at is None
    assert job.topic.source_url  # select_topic's own data survives


def test_resume_keeps_source_text_when_research_succeeded(job_at):
    job = resume(J(job_at("failed", failed_at="researched")))
    assert job.topic.source_text_file and job.topic.source_sha256


def test_resume_clears_provider_provenance_by_stage(job_at):
    d = job_at("failed", failed_at="scripted")
    d["provenance"] = {"llm_provider": "gemini", "image_provider": "cloudflare"}
    job = resume(J(d))
    assert job.provenance.llm_provider == "gemini"  # scripting is done
    assert job.provenance.image_provider == ""  # images belong to a later stage


def test_researched_requires_source_text(job_at):
    d = job_at("researched")
    d["topic"]["source_text_file"] = ""
    with pytest.raises(ValidationError, match="source_text_file"):
        J(d)


def test_queued_must_not_carry_source_text(job_at):
    d = job_at("queued")
    d["topic"]["source_sha256"] = "c" * 64
    with pytest.raises(ValidationError, match="stale"):
        J(d)


@pytest.mark.parametrize("bad", ["../x.txt", "/etc/passwd", r"C:\x.txt", "a/../../x"])
def test_source_text_file_must_be_plain_relative(job_at, bad):
    d = job_at("researched")
    d["topic"]["source_text_file"] = bad
    with pytest.raises(ValidationError, match="plain relative path"):
        J(d)


def test_source_sha_shape(job_at):
    d = job_at("researched")
    d["topic"]["source_sha256"] = "not-a-hash"
    with pytest.raises(ValidationError, match="64 lowercase hex"):
        J(d)


def test_errors_do_not_leak_job_contents(sample):
    sample["script"]["scenes"][0]["voiceover"] = ""
    with pytest.raises(ValidationError) as ei:
        J(sample)
    assert "Kintsugi" not in str(ei.value)  # hide_input_in_errors
