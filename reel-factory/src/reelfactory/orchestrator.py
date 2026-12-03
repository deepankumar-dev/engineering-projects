"""orchestrate: one bounded unit of work per invocation. It NEVER publishes (publish is M6, after approval).

Order of preference, so a run does the most useful thing and stops:
 1. resume/advance the oldest unfinished job (a failed job only if its stage has attempts left and any
    recorded quota reset has passed)
 2. otherwise start ONE new job from the curated topic list, unless videos are waiting for your approval
    (orchestrator.max_pending_review) or a job is blocked on a quota (a new job would hit the same wall)
A job whose SCRIPT verify rejected is sent back to write_script with the reviewer's notes (at most
orchestrator.max_rewrites times, then it needs a human). A failure that is not a verdict on the script
(outage, quota, network, bug) is only retried, and an unchanged script is never verified twice.
Then it runs that job through assemble and stops at "rendered". Exit code is non-zero only if this run's
own work failed; jobs that need a human are listed in the summary every run.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from reelfactory.models import Job, RewriteRefused, Status, is_approved, resume
from reelfactory.pipeline import STAGES, already_done
from reelfactory.rewrite import build_feedback, plan_rewrite
from reelfactory.settings import Settings
from reelfactory.stages.runner import StageFn, run_stage
from reelfactory.store import CorruptJob, JobStore
from reelfactory.topics import TopicsError, select_topic

LOCK_NAME = ".orchestrator.lock"


class LockHeld(Exception):
    """Another orchestrator run holds the lock (or crashed recently); this run does nothing."""


class RunLock:
    """A lock file created exclusively. Stale (older than `stale_sec`) means a crashed run: it is replaced."""

    def __init__(self, root: Path, stale_sec: float, now: Callable[[], datetime]) -> None:
        self._path = root / LOCK_NAME
        self._stale = stale_sec
        self._now = now
        self._held = False

    def __enter__(self) -> RunLock:
        for _ in range(2):
            try:
                fd = os.open(self._path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                age = self._now().timestamp() - self._path.stat().st_mtime
                if age <= self._stale:
                    raise LockHeld(f"{self._path} exists ({age:.0f}s old); another run is active") from None
                self._path.unlink(missing_ok=True)  # presumed crashed; loop once to take it
                continue
            with os.fdopen(fd, "w") as f:
                f.write(f"pid {os.getpid()} at {self._now().isoformat()}\n")
            self._held = True
            return self
        raise LockHeld(f"could not take {self._path}")

    def __exit__(self, *_: object) -> None:
        if self._held:
            self._path.unlink(missing_ok=True)


@dataclass
class Plan:
    action: str  # "advance" | "resume" | "rewrite" | "start" | "idle"
    job_id: str = ""
    why: str = ""
    stuck: list[str] = field(default_factory=list)  # failed jobs that need a human
    pending_review: list[str] = field(default_factory=list)


def plan_work(store: JobStore, settings: Settings, now: datetime) -> Plan:
    candidate: tuple[str, str] | None = None
    blocked: list[str] = []
    stuck: list[str] = []
    pending: list[str] = []
    for job_id in store.list_ids():
        try:
            job = store.load(job_id)
        except CorruptJob as e:
            stuck.append(f"{job_id}: unreadable ({str(e)[:120]})")
            continue
        if job.status is Status.PUBLISHED:
            continue
        if job.status is Status.RENDERED:
            if not is_approved(job):
                pending.append(job_id)
            continue
        if job.status is Status.FAILED:
            last = job.errors[-1] if job.errors else None
            if last is not None and last.kind == "verification":
                # A verdict on the script: retrying it cannot help, only a rewrite can (never "resume").
                limit = settings.orchestrator.max_rewrites
                try:
                    build_feedback(job)  # is there anything the writer could act on?
                except RewriteRefused as e:
                    stuck.append(f"{job_id}: verification failed and a rewrite cannot fix it ({e})")
                else:
                    if job.rewrites >= limit:
                        stuck.append(
                            f"{job_id}: verification still failing after {job.rewrites} rewrite(s); "
                            "the script needs a human"
                        )
                    elif candidate is None:
                        candidate = (job_id, "rewrite")
            elif last is not None and last.retry_after is not None and now < last.retry_after:
                blocked.append(f"{job_id}: waiting for quota reset at {last.retry_after:%Y-%m-%d %H:%M} UTC")
            elif last is not None and job.attempts.get(last.stage, 0) >= settings.max_attempts:
                stuck.append(f"{job_id}: stage {last.stage!r} used all {settings.max_attempts} attempts")
            elif candidate is None:
                candidate = (job_id, "resume")
            continue
        if candidate is None:
            candidate = (job_id, "advance")
    if candidate is not None:
        return Plan(candidate[1], candidate[0], "oldest unfinished job", stuck, pending)
    if blocked:
        why = "; ".join(blocked) + " (no new job: it would hit the same quota)"
        return Plan("idle", why=why, stuck=stuck, pending_review=pending)
    limit = settings.orchestrator.max_pending_review
    if len(pending) >= limit:
        why = f"{len(pending)} rendered video(s) await your approval (limit {limit})"
        return Plan("idle", why=why, stuck=stuck, pending_review=pending)
    return Plan(
        "start", why="nothing unfinished; starting the next topic", stuck=stuck, pending_review=pending
    )


@dataclass
class RunReport:
    ok: bool = True
    lines: list[str] = field(default_factory=list)
    job_id: str = ""

    def say(self, line: str) -> None:
        self.lines.append(line)


def worst_case_llm_calls(settings: Settings) -> int:
    """LLM calls for one job that is rewritten the maximum number of times, every call answering first time.

    research asks once; each write_script + verify cycle asks once to write, then every verify pass asks once
    about the script and once per cited fact (at most max_facts). Retries after invalid answers or provider
    failures come on top of this: the per-run call budget (orchestrator.max_llm_calls) is what stops those.
    """
    verify_calls = settings.verify.llm_passes * (1 + settings.max_facts)
    return 1 + (1 + settings.orchestrator.max_rewrites) * (1 + verify_calls)


def rewrite_failed_job(store: JobStore, job_id: str, settings: Settings, report: RunReport) -> bool:
    """Send a verification-failed job back to write_script. False, with a NEEDS YOU line, if it may not be."""
    job = store.load(job_id)
    limit = settings.orchestrator.max_rewrites
    try:
        rewritten = plan_rewrite(job, limit)
    except RewriteRefused as e:
        report.ok = False
        report.say(f"NEEDS YOU: {job_id}: the script failed verification and will not be rewritten: {e}")
        return False
    store.save(rewritten)
    report.say(
        f"{job_id}: verify rejected the script; rewriting ({rewritten.rewrites} of {limit}) "
        f"with {len(rewritten.rewrite_feedback)} note(s) from the reviewer"
    )
    return True


def run_job(
    store: JobStore,
    job_id: str,
    make_stage: Callable[[str], StageFn],
    report: RunReport,
    deadline: float,
    clock: Callable[[], float],
    settings: Settings,
    stages: Sequence[tuple[str, str]] = STAGES,
) -> None:
    """Run the remaining stages through assemble. Stops cleanly (job stays resumable) at the time budget.

    A verification failure sends the job back to write_script (rewrite_failed_job) and the stages start over,
    so the new script passes through verify again; the number of rewrites is capped, so this loop ends.
    """
    for _ in range(settings.orchestrator.max_rewrites + 1):
        if not _run_stages(store, job_id, make_stage, report, deadline, clock, stages, settings):
            return


def _run_stages(
    store: JobStore,
    job_id: str,
    make_stage: Callable[[str], StageFn],
    report: RunReport,
    deadline: float,
    clock: Callable[[], float],
    stages: Sequence[tuple[str, str]],
    settings: Settings,
) -> bool:
    """One pass over the stages. True = the job went back for a rewrite, so run the pass again."""
    for name, through in stages:
        job = store.load(job_id)
        if already_done(job, name, through):
            continue
        if clock() > deadline:
            report.say(f"{job_id}: time budget reached before {name}; the next run continues from here")
            return False
        try:
            job = run_stage(store, job_id, name, make_stage(name))
        except Exception as e:
            report.say(f"{job_id}: {name} FAILED: {type(e).__name__}: {str(e)[:300]}")
            failed = store.load(job_id)
            if failed.errors and failed.errors[-1].kind == "verification":
                if rewrite_failed_job(store, job_id, settings, report):
                    return True
            else:
                report.ok = False
            return False
        report.say(f"{job_id}: {name} ok -> {job.status.value}")
    return False


def orchestrate(
    store: JobStore,
    settings: Settings,
    *,
    make_stage: Callable[[str], StageFn],
    topics_path: Path,
    dry_run: bool = False,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    clock: Callable[[], float] = time.monotonic,
    stages: Sequence[tuple[str, str]] = STAGES,  # tests run a prefix of the pipeline
) -> RunReport:
    report = RunReport()
    deadline = clock() + settings.orchestrator.max_run_sec

    needed = worst_case_llm_calls(settings)
    if needed > settings.orchestrator.max_llm_calls:
        report.say(
            f"note: a job rewritten {settings.orchestrator.max_rewrites} times can need about {needed} LLM "
            f"calls but orchestrator.max_llm_calls is {settings.orchestrator.max_llm_calls}; such a job "
            "stops on the call budget and continues next run"
        )
    if dry_run:
        _describe(plan_work(store, settings, now()), report)
        return report
    try:
        with RunLock(store.root, settings.orchestrator.lock_stale_sec, now):
            plan = plan_work(store, settings, now())
            _describe(plan, report)
            job_id = plan.job_id
            if plan.action == "start":
                try:
                    started, notes = select_topic(store, topics_path)
                except TopicsError as e:
                    report.ok = False
                    report.say(f"no topic chosen: {e}")
                    return report
                for n in notes:
                    report.say(n)
                if started is None:
                    report.ok = False
                    report.say("the topic list is used up (or every remaining entry is denied): add topics")
                    return report
                job_id = started.job_id
                report.say(f"started {job_id}: {started.topic.title}")
            elif plan.action == "resume":
                resumed: Job = resume(store.load(job_id), settings.max_attempts)
                store.save(resumed)
                report.say(f"resumed {job_id} at {resumed.status.value}")
            elif plan.action == "rewrite":
                if not rewrite_failed_job(store, job_id, settings, report):
                    return report
            if job_id:
                report.job_id = job_id
                run_job(store, job_id, make_stage, report, deadline, clock, settings, stages)
    except LockHeld as e:
        report.ok = False
        report.say(f"not running: {e}")
    return report


def _describe(plan: Plan, report: RunReport) -> None:
    report.say(f"plan: {plan.action}" + (f" {plan.job_id}" if plan.job_id else "") + f" ({plan.why})")
    for s in plan.stuck:
        report.say(f"NEEDS YOU: {s}")
    for p in plan.pending_review:
        report.say(f"awaiting approval: {p}")
