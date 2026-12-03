"""Local-file job store: one JSON file per job, validated on every load and save.

M6 will add a cloud-backed store with the same three methods, because GitHub
Actions runners are wiped after each run.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from reelfactory.models import Job, is_allowed_transition


class JobNotFound(Exception):
    pass


class IllegalTransition(Exception):
    """Save would skip a stage or move a job backwards."""


class CorruptJob(Exception):
    """A stored file exists but no longer satisfies the Job schema."""


class SourceTampered(Exception):
    """Saved source text is missing or no longer matches the hash recorded at research."""


class InvalidJob(Exception):
    """save() was given a job that violates the Job schema; nothing was written."""


def _describe(job_id: str, err: ValidationError) -> str:
    """One readable line per problem, prefixed with the job id.

    Pydantic's default text is verbose; at 2 a.m. you want
    "job 2026-10-14-001: script.scenes.0.fact_ids: List should have at least 1 item".
    """
    lines = []
    for e in err.errors(include_url=False, include_input=False):
        loc = ".".join(str(part) for part in e["loc"])
        msg = e["msg"].removeprefix("Value error, ")
        lines.append(f"job {job_id}: {loc + ': ' if loc else ''}{msg}")
    return "\n".join(lines)


class JobStore:
    # KNOWN LIMIT: save() is read-then-write, so two simultaneous runs on the
    # same job can race. v1 mitigation: a `concurrency:` group in the GitHub
    # Actions workflow (M6) so only one run executes at a time. In the hosted
    # DB, use a conditional update ("... WHERE status = <old status>").

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, job_id: str) -> Path:
        # job_id is regex-validated by Job, but ids can arrive as raw strings
        # here (load), so refuse anything that could escape the directory.
        if not job_id or any(c in job_id for c in "/\\."):
            raise ValueError(f"invalid job_id {job_id!r}")
        return self.root / f"{job_id}.json"

    def _atomic_write(self, path: Path, data: str) -> None:
        # Write to a temp file in the same dir, then rename: a crash mid-write
        # leaves the old file intact instead of a half-written one.
        fd, tmp = tempfile.mkstemp(dir=self.root, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def save(self, job: Job) -> Path:
        """Atomically write the job. Re-validates first, since fields can be mutated."""
        job_id = job.job_id
        try:
            job = Job.model_validate(job.model_dump())
        except ValidationError as e:
            raise InvalidJob(_describe(job_id, e)) from e
        path = self._path(job.job_id)
        # Compare with what is on disk: a single record can't know its past,
        # but the store can. Blocks queued->rendered, verified->scripted, etc.
        if path.exists():
            old = self.load(job.job_id)
            if not is_allowed_transition(old, job):
                raise IllegalTransition(
                    f"{job.job_id}: {old.status.value} -> {job.status.value} is not allowed"
                    + (f" (failed at {old.failed_at_stage.value}; use resume)" if old.failed_at_stage else "")
                )
        self._atomic_write(path, job.model_dump_json(indent=2))
        return path

    def load(self, job_id: str) -> Job:
        path = self._path(job_id)
        if not path.exists():
            raise JobNotFound(job_id)
        try:
            return Job.model_validate_json(path.read_text(encoding="utf-8"))
        except ValidationError as e:
            raise CorruptJob(_describe(job_id, e)) from e

    # --- binary assets (pictures, audio, captions, video) ---
    # One directory per job. The hosted store (M6) must provide the same two methods.

    def asset_dir(self, job_id: str) -> Path:
        """The job's asset directory (created on first use). `job_id` is validated like a filename."""
        directory = self.root / self._path(job_id).stem
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def asset_path(self, job_id: str, rel: str) -> Path:
        """Resolve a relative path inside the job's asset directory; refuses anything that escapes it."""
        base = self.asset_dir(job_id).resolve()
        path = (base / rel).resolve()
        if path != base and base not in path.parents:
            raise ValueError(f"asset path {rel!r} escapes the job directory")
        return path

    def list_ids(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.json"))

    def next_job_id(self, today: date | None = None) -> str:
        """Next free YYYY-MM-DD-NNN for today."""
        prefix = (today or date.today()).isoformat()
        taken = [int(i[-3:]) for i in self.list_ids() if i.startswith(prefix + "-")]
        return f"{prefix}-{max(taken, default=0) + 1:03d}"

    # --- source text (saved by research, read by verify) ---
    # The hosted store (M6) must implement these two methods too.

    def save_source(self, job_id: str, text: str) -> tuple[str, str]:
        """Save fetched article text. Returns (relative path, sha256 of the text)."""
        rel = f"{self._path(job_id).stem}.source.txt"
        self._atomic_write(self.root / rel, text)
        return rel, hashlib.sha256(text.encode("utf-8")).hexdigest()

    def load_source(self, job: Job) -> str:
        """Read a job's saved source text, refusing it if it no longer matches the recorded hash."""
        rel, expected = job.topic.source_text_file, job.topic.source_sha256
        if not rel or not expected:
            raise SourceTampered(f"job {job.job_id}: no source text recorded (research has not run)")
        path = (self.root / rel).resolve()
        if path.parent != self.root.resolve():  # defense in depth; Topic already forbids ".."
            raise SourceTampered(f"job {job.job_id}: source path escapes the store")
        if not path.exists():
            raise SourceTampered(f"job {job.job_id}: source file {rel} is missing")
        text = path.read_bytes().decode("utf-8")  # bytes: no newline translation, hash stays exact
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != expected:
            raise SourceTampered(f"job {job.job_id}: source text changed since research (hash mismatch)")
        return text
