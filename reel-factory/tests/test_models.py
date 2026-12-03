import pytest
from pydantic import ValidationError

from reelfactory.models import Job, Post, Script, Status, content_digest


def reject(data: dict, match: str) -> None:
    with pytest.raises(ValidationError, match=match):
        Job.model_validate(data)


def test_valid_sample_loads(sample):
    job = Job.model_validate(sample)
    assert job.status is Status.PUBLISHED
    assert len(job.script.scenes) == 2


def test_queued_job_needs_only_a_topic():
    job = Job.model_validate(
        {
            "job_id": "2026-10-14-002",
            "topic": {"title": "X", "source_url": "https://en.wikipedia.org/wiki/X"},
        }
    )
    assert job.status is Status.QUEUED
    assert job.facts == [] and job.script is None


def test_typo_key_rejected(sample):
    sample["script"]["scenes"][0]["fact_id"] = ["f1"]
    reject(sample, "fact_id")


def test_scene_without_fact_ids_rejected(sample):
    sample["script"]["scenes"][0]["fact_ids"] = []
    reject(sample, "fact_ids")


def test_scene_citing_unknown_fact_rejected(sample):
    sample["script"]["scenes"][0]["fact_ids"] = ["f99"]
    reject(sample, "unknown fact ids")


def test_duplicate_fact_ids_rejected(sample):
    sample["facts"][1]["id"] = "f1"
    reject(sample, "fact ids must be unique")


def test_duplicate_scene_ids_rejected(sample):
    sample["script"]["scenes"][1]["id"] = 1
    reject(sample, "scene ids must be unique")


def test_duration_sum_far_from_target_rejected(sample):
    sample["script"]["scenes"][1]["duration_sec"] = 30  # total 40 vs target 20
    reject(sample, "durations sum to 40s")


def test_duration_within_tolerance_accepted(sample):
    sample["script"]["scenes"][1]["duration_sec"] = 12  # total 22, +10%
    sample["checks"]["content_sha256"] = content_digest(
        Script.model_validate(sample["script"]), Post.model_validate(sample["post"])
    )  # re-verified
    Job.model_validate(sample)


def test_non_wikipedia_source_rejected(sample):
    sample["topic"]["source_url"] = "https://example.com/kintsugi"
    reject(sample, "source_url")


def test_lookalike_domain_rejected(sample):
    sample["topic"]["source_url"] = "https://evilwikipedia.org/wiki/Kintsugi"
    reject(sample, "source_url")


def test_bad_job_id_rejected(sample):
    sample["job_id"] = "../../etc/passwd"
    reject(sample, "job_id")


def test_unknown_status_rejected(sample):
    sample["status"] = "done"
    reject(sample, "status")


def test_unknown_schema_version_rejected(sample):
    sample["schema_version"] = "2.0"
    reject(sample, "unsupported schema_version")


def test_verified_requires_clean_checks(sample):
    sample["status"] = "verified"
    sample["checks"]["unsupported_claims"] = ["Kintsugi was invented in 1900"]
    reject(sample, "requires claims_verified")


def test_verified_requires_claims_verified_flag(sample):
    sample["status"] = "verified"
    sample["checks"]["claims_verified"] = False
    reject(sample, "requires claims_verified")


def test_published_requires_media_id(sample):
    sample["publish"]["media_id"] = ""
    reject(sample, "requires publish.media_id")


def test_scripted_requires_script(sample):
    sample["status"] = "scripted"
    sample["script"] = None
    reject(sample, "requires script and post")


def test_failed_status_is_allowed_with_partial_data(job_at):
    d = job_at("failed", failed_at="researched")
    d["errors"] = [{"stage": "write_script", "message": "invalid JSON after 2 retries"}]
    job = Job.model_validate(d)
    assert job.status is Status.FAILED and job.failed_at_stage is Status.RESEARCHED


def test_assignment_is_revalidated(sample):
    job = Job.model_validate(sample)
    with pytest.raises(ValidationError):
        job.status = "bogus"


def test_allowed_domains_come_from_config(sample, tmp_path, monkeypatch):
    from reelfactory import settings

    cfg = tmp_path / "s.yaml"
    cfg.write_text("allowed_source_domains:\n  - themoviedb.org\n")
    monkeypatch.setenv("REELFACTORY_CONFIG", str(cfg))
    settings.get_settings.cache_clear()
    try:
        reject(sample, "themoviedb.org")  # wikipedia no longer allowed
        sample["topic"]["source_url"] = "https://www.themoviedb.org/movie/1"
        Job.model_validate(sample)
    finally:
        monkeypatch.undo()
        settings.get_settings.cache_clear()
