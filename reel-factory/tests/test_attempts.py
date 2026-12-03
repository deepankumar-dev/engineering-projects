"""A stage that keeps failing must stop being resumable (no infinite free-tier burn)."""

from functools import partial

import pytest
from pydantic import ValidationError

from helpers import FakeLLM
from reelfactory import cli
from reelfactory.blocklist import blocked_terms_for
from reelfactory.models import Job, TooManyAttempts, resume
from reelfactory.settings import get_settings
from reelfactory.stages.runner import run_stage
from reelfactory.stages.verify import VerificationFailed, verify
from reelfactory.store import JobStore
from verify_helpers import JOB_ID, Verifier, make_verify_job

S = get_settings()


def run_verify(store, llm):
    fn = partial(verify, store=store, providers=[llm], settings=S, blocked_terms=blocked_terms_for(S))
    return run_stage(store, JOB_ID, "verify", fn)


def plant_bad_number(d):
    d["script"]["scenes"][0]["voiceover"] = "Kintsugi began in 1900."  # deterministic failure, every time


def fail_once(store):
    with pytest.raises(VerificationFailed):
        run_verify(store, FakeLLM([]))


def test_success_counts_one_attempt(tmp_path):
    store = JobStore(tmp_path)
    job = make_verify_job(store)
    done = run_verify(store, Verifier(job))
    assert done.attempts == {"verify": 1}


def test_idempotent_noop_is_not_an_attempt(tmp_path):
    store = JobStore(tmp_path)
    job = make_verify_job(store)
    llm = Verifier(job)
    run_verify(store, llm)
    assert run_verify(store, llm).attempts == {"verify": 1}


def test_failure_counts_and_survives_resume(tmp_path):
    store = JobStore(tmp_path)
    make_verify_job(store, plant_bad_number)
    fail_once(store)
    failed = store.load(JOB_ID)
    assert failed.attempts == {"verify": 1}
    assert resume(failed).attempts == {"verify": 1}  # resume must not reset the counter


def test_identical_failure_cannot_loop_forever(tmp_path):
    store = JobStore(tmp_path)
    make_verify_job(store, plant_bad_number)
    for _ in range(2):  # attempts 1 and 2 may be resumed...
        fail_once(store)
        store.save(resume(store.load(JOB_ID)))
    fail_once(store)  # ...the 3rd failure may not
    failed = store.load(JOB_ID)
    assert failed.attempts == {"verify": 3}
    with pytest.raises(TooManyAttempts, match=r"stage 'verify' has run 3 times \(max 3\)"):
        resume(failed)


def test_limit_is_configurable(tmp_path):
    store = JobStore(tmp_path)
    make_verify_job(store, plant_bad_number)
    fail_once(store)
    with pytest.raises(TooManyAttempts):
        resume(store.load(JOB_ID), max_attempts=1)
    assert resume(store.load(JOB_ID), max_attempts=2).attempts == {"verify": 1}


def test_cli_resume_refuses_and_says_why(tmp_path, capsys):
    store = JobStore(tmp_path)
    make_verify_job(store, plant_bad_number)
    failed = store.load(JOB_ID)
    for _ in range(S.max_attempts):
        fail_once(store)
        if store.load(JOB_ID).attempts["verify"] < S.max_attempts:
            store.save(resume(store.load(JOB_ID)))
    assert cli.main(["--jobs-dir", str(tmp_path), "resume", "--job", failed.job_id]) == 1
    err = capsys.readouterr().err
    assert "TooManyAttempts" in err and "max 3" in err
    assert store.load(JOB_ID).status.value == "failed"  # left as is, nothing silently reset


def test_negative_attempts_rejected(tmp_path):
    job = make_verify_job(JobStore(tmp_path))
    with pytest.raises(ValidationError, match="attempts"):
        Job.model_validate({**job.model_dump(), "attempts": {"verify": -1}})
