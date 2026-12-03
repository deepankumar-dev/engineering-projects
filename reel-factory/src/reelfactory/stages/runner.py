"""Shared stage plumbing.

Stage functions take a JobStore (never a path), so the store is the only way a
job gets written. `run_stage` is the only place failures are recorded.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from reelfactory.models import Job, Status
from reelfactory.store import JobStore

StageFn = Callable[[Job], Job]


def evolve(job: Job, **changes: Any) -> Job:
    """New validated Job with `changes` applied.

    Goes through full validation (unlike model_copy), so a stage can't produce
    a record that breaks the schema or status rules. Dict values for nested
    models (e.g. topic=...) replace the whole section; pass complete sections.
    """
    return Job.model_validate({**job.model_dump(), **changes})


class ReportedFailure(Exception):
    """A stage failure that carries data worth saving on the failed job (e.g. verify's report).

    `updates` maps Job field names to values and is applied when the job is marked failed.
    """

    def __init__(self, message: str, updates: dict[str, Any]) -> None:
        super().__init__(message)
        self.updates = updates


def with_attempt(job: Job, stage: str) -> Job:
    return evolve(job, attempts={**job.attempts, stage: job.attempts.get(stage, 0) + 1})


def mark_failed(job: Job, stage: str, error: Exception) -> Job:
    """Record the failure.

    An error may carry optional attributes:
    - `failure_kind` ("verification": the content was judged wrong, so only a rewrite can help and
      retrying cannot; see StageError.kind)
    - `retry_after` (a timezone-aware datetime before which retrying is pointless, recorded on the error)
    - `free_retry` (True: not the code's fault, e.g. a daily quota, so it does not use up one of the
      stage's `max_attempts`)
    """
    message = f"{type(error).__name__}: {error}"[:2000]
    extra = error.updates if isinstance(error, ReportedFailure) else {}
    record: dict[str, Any] = {"stage": stage, "message": message, "kind": getattr(error, "failure_kind", "")}
    retry_after = getattr(error, "retry_after", None)
    if retry_after is not None:
        record["retry_after"] = retry_after
    used = 0 if getattr(error, "free_retry", False) else 1
    return evolve(
        job,
        **extra,
        status=Status.FAILED,
        failed_at_stage=job.status,
        errors=[*(e.model_dump() for e in job.errors), record],
        attempts={**job.attempts, stage: job.attempts.get(stage, 0) + used},
    )


def run_stage(store: JobStore, job_id: str, stage: str, fn: StageFn) -> Job:
    """Load the job, run one stage, save the result.

    On any exception the job is saved as FAILED (remembering where it failed)
    and the exception is re-raised, so nothing downstream runs and nothing is
    published (fail closed).
    """
    job = store.load(job_id)
    if job.status is Status.FAILED:
        raise RuntimeError(f"job {job_id} is failed at {job.failed_at_stage}; resume it first")
    try:
        new = fn(job)
    except Exception as e:
        store.save(mark_failed(job, stage, e))
        raise
    if new == job:  # idempotent no-op: the stage had nothing to do, so it isn't an attempt
        return new
    new = with_attempt(new, stage)
    store.save(new)
    return new
