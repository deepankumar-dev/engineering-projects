import json

import pytest

from reelfactory.models import Job
from reelfactory.store import CorruptJob, IllegalTransition, InvalidJob, JobNotFound, JobStore


def test_roundtrip(tmp_path, sample):
    store = JobStore(tmp_path)
    job = Job.model_validate(sample)
    store.save(job)
    assert store.load(job.job_id) == job
    assert store.list_ids() == [job.job_id]


def test_load_missing(tmp_path):
    with pytest.raises(JobNotFound):
        JobStore(tmp_path).load("2026-10-14-999")


def test_corrupt_file_gives_clear_error(tmp_path, sample):
    sample["script"]["scenes"][0]["fact_ids"] = []
    (tmp_path / "2026-10-14-001.json").write_text(json.dumps(sample))
    with pytest.raises(CorruptJob, match="fact_ids"):
        JobStore(tmp_path).load("2026-10-14-001")


def test_save_rejects_job_mutated_into_invalid_state(tmp_path, sample):
    store = JobStore(tmp_path)
    job = Job.model_validate(sample)
    # model_construct bypasses validation, simulating a stage that corrupted the record
    bad = Job.model_construct(**{**job.__dict__, "facts": []})
    with pytest.raises(InvalidJob):
        store.save(bad)
    assert store.list_ids() == []  # nothing half-written


def test_path_traversal_refused(tmp_path):
    with pytest.raises(ValueError):
        JobStore(tmp_path).load("../secret")


def test_no_temp_files_left_behind(tmp_path, sample):
    store = JobStore(tmp_path)
    store.save(Job.model_validate(sample))
    assert [p.name for p in tmp_path.iterdir()] == ["2026-10-14-001.json"]


def _save_at(store, job_at, status, failed_at=None):
    job = Job.model_validate(job_at(status, failed_at))
    store.save(job)
    return job


def test_skipping_a_stage_is_refused(tmp_path, job_at):
    store = JobStore(tmp_path)
    _save_at(store, job_at, "queued")
    with pytest.raises(IllegalTransition, match="queued -> rendered"):
        _save_at(store, job_at, "rendered")
    assert store.load("2026-10-14-001").status.value == "queued"


def test_going_backwards_is_refused(tmp_path, job_at):
    store = JobStore(tmp_path)
    _save_at(store, job_at, "verified")
    with pytest.raises(IllegalTransition, match="verified -> scripted"):
        _save_at(store, job_at, "scripted")


def test_one_step_forward_and_resave_allowed(tmp_path, job_at):
    store = JobStore(tmp_path)
    _save_at(store, job_at, "scripted")
    _save_at(store, job_at, "scripted")  # idempotent re-run
    _save_at(store, job_at, "verified")


def test_failed_must_record_where_it_failed(tmp_path, job_at):
    store = JobStore(tmp_path)
    _save_at(store, job_at, "scripted")
    with pytest.raises(IllegalTransition):  # claims it failed at researched, was scripted
        _save_at(store, job_at, "failed", failed_at="researched")
    _save_at(store, job_at, "failed", failed_at="scripted")


def test_resume_only_to_failed_at_stage(tmp_path, job_at):
    store = JobStore(tmp_path)
    _save_at(store, job_at, "scripted")
    _save_at(store, job_at, "failed", failed_at="scripted")
    with pytest.raises(IllegalTransition, match="use resume"):
        _save_at(store, job_at, "verified")
    with pytest.raises(IllegalTransition):
        _save_at(store, job_at, "queued")
    _save_at(store, job_at, "scripted")


def test_published_is_terminal(tmp_path, job_at):
    store = JobStore(tmp_path)
    _save_at(store, job_at, "published")
    with pytest.raises(IllegalTransition):
        _save_at(store, job_at, "rendered")


def test_old_schema_version_fails_clearly_on_load(tmp_path, sample):
    sample["schema_version"] = "0.9"
    (tmp_path / "2026-10-14-001.json").write_text(json.dumps(sample))
    with pytest.raises(CorruptJob, match="unsupported schema_version"):
        JobStore(tmp_path).load("2026-10-14-001")


def test_load_error_names_job_and_field(tmp_path, sample):
    sample["script"]["scenes"][0]["fact_ids"] = ["f9"]
    (tmp_path / "2026-10-14-001.json").write_text(json.dumps(sample))
    with pytest.raises(CorruptJob) as ei:
        JobStore(tmp_path).load("2026-10-14-001")
    msg = str(ei.value)
    assert msg == "job 2026-10-14-001: scene 1 cites unknown fact ids ['f9']"


def test_save_error_names_job_and_hides_contents(tmp_path, sample):
    job = Job.model_validate(sample)
    bad = Job.model_construct(**{**job.__dict__, "facts": []})
    with pytest.raises(InvalidJob) as ei:
        JobStore(tmp_path).save(bad)
    assert str(ei.value).startswith("job 2026-10-14-001: ")
    assert "Kintsugi mends" not in str(ei.value)


def test_next_job_id_counts_per_day(tmp_path, sample):
    from datetime import date

    store = JobStore(tmp_path)
    day = date(2026, 10, 14)
    assert store.next_job_id(day) == "2026-10-14-001"
    store.save(Job.model_validate(sample))  # 2026-10-14-001
    assert store.next_job_id(day) == "2026-10-14-002"
    assert store.next_job_id(date(2026, 10, 15)) == "2026-10-15-001"


def test_source_text_is_not_listed_as_a_job(tmp_path):
    store = JobStore(tmp_path)
    store.save_source("2026-10-14-001", "text")
    assert store.list_ids() == []


def test_source_path_traversal_refused(tmp_path, job_at):
    from reelfactory.store import SourceTampered

    d = job_at("researched")
    d["topic"]["source_text_file"] = "sub/x.txt"  # passes the model, is outside the store root
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "x.txt").write_text("hello")
    with pytest.raises(SourceTampered, match="escapes"):
        JobStore(tmp_path).load_source(Job.model_validate(d))
