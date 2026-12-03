"""Pydantic models for the job record that flows through every pipeline stage.

Rules live on the models so a bad record fails where it is created, not three
stages later. Cross-field rules are marked "RULE" below.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal
from urllib.parse import urlparse

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from reelfactory.settings import get_settings

SCHEMA_VERSION = "1.0"

# RULE: scene durations must sum to within this fraction of the target.
# Real voice-over lengths are only known after TTS, so this is a sanity check
# on the plan, not an exact match.
DURATION_TOLERANCE = 0.15


class _Strict(BaseModel):
    # forbid: a typo'd key (e.g. "fact_id") is an error, not silently dropped.
    # validate_assignment: stages mutate jobs in place; re-check on each assignment.
    # hide_input_in_errors: keeps job contents (and the huge input dump) out of
    # error messages and logs.
    model_config = ConfigDict(extra="forbid", validate_assignment=True, hide_input_in_errors=True)


class Status(StrEnum):
    QUEUED = "queued"
    RESEARCHED = "researched"
    SCRIPTED = "scripted"
    VERIFIED = "verified"
    RENDERED = "rendered"
    PUBLISHED = "published"
    FAILED = "failed"


# Happy-path order. FAILED is deliberately outside it: a failed job keeps the
# data of whatever stage it reached, so it can resume.
_STATUS_ORDER = [
    Status.QUEUED,
    Status.RESEARCHED,
    Status.SCRIPTED,
    Status.VERIFIED,
    Status.RENDERED,
    Status.PUBLISHED,
]


def status_rank(status: Status) -> int:
    """Position on the happy path; -1 for FAILED."""
    return _STATUS_ORDER.index(status) if status in _STATUS_ORDER else -1


class Topic(_Strict):
    title: str = Field(min_length=1)
    source_type: str = "wikipedia"
    source_url: str
    # Written by the research stage (not select_topic), so resume clears them
    # together with `facts`. The fetched source text is saved by the store at
    # `source_text_file` (relative path); source_sha256 lets verify detect that
    # the saved text changed after research.
    retrieved_at: AwareDatetime | None = None
    source_text_file: str = ""
    source_sha256: str = ""

    @field_validator("source_sha256")
    @classmethod
    def _sha_shape(cls, v: str) -> str:
        if v and not re.fullmatch(r"[0-9a-f]{64}", v):
            raise ValueError("source_sha256 must be 64 lowercase hex characters")
        return v

    @field_validator("source_text_file")
    @classmethod
    def _relative_path(cls, v: str) -> str:
        # Relative and inside the store only: no absolute paths, no "..".
        if v and (v.startswith(("/", "\\")) or ".." in v.replace("\\", "/").split("/") or ":" in v):
            raise ValueError(f"source_text_file must be a plain relative path, got {v!r}")
        return v

    @field_validator("source_url")
    @classmethod
    def _source_is_wiki(cls, v: str) -> str:
        parsed = urlparse(v)
        host = (parsed.hostname or "").lower()
        allowed = get_settings().allowed_source_domains  # config/settings.yaml
        ok_host = any(host == d or host.endswith("." + d) for d in allowed)
        if parsed.scheme != "https" or not ok_host:
            raise ValueError(f"source_url must be https on one of {allowed}, got {v!r}")
        return v


class Fact(_Strict):
    id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    # Short snippet copied from the retrieved source; verify (M3) checks it.
    evidence: str = Field(min_length=1)


class Scene(_Strict):
    id: int = Field(ge=1)
    voiceover: str = Field(min_length=1)
    # A one-line on-screen headline; longer text would not fit the caption zone.
    caption: str = Field(min_length=1, max_length=28)
    image_prompt: str = Field(min_length=1)
    # RULE: every scene cites at least one fact, so every sentence is traceable.
    fact_ids: list[str] = Field(min_length=1)
    duration_sec: float = Field(gt=0)


class Script(_Strict):
    language: str = "en"
    target_duration_sec: float = Field(gt=0)
    # Spoken aloud as the first line of the video and shown big on screen, so keep it short.
    hook: str = Field(min_length=1, max_length=140)
    scenes: list[Scene] = Field(min_length=1)

    @model_validator(mode="after")
    def _scenes_consistent(self) -> Script:
        ids = [s.id for s in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError(f"scene ids must be unique, got {ids}")

        total = sum(s.duration_sec for s in self.scenes)
        low = self.target_duration_sec * (1 - DURATION_TOLERANCE)
        high = self.target_duration_sec * (1 + DURATION_TOLERANCE)
        if not low <= total <= high:
            raise ValueError(
                f"scene durations sum to {total:g}s; must be within "
                f"{DURATION_TOLERANCE:.0%} of target {self.target_duration_sec:g}s "
                f"({low:g}-{high:g}s)"
            )
        return self


class Post(_Strict):
    caption: str = Field(min_length=1)
    hashtags: list[str] = Field(default_factory=list)
    ai_label: bool = True
    source_credit: str = Field(min_length=1)


def content_digest(script: Script, post: Post) -> str:
    """SHA-256 of everything that gets published: the script AND the post.

    Canonical JSON (sorted keys, fixed separators, no ASCII escaping) so the
    hash changes only when content changes, never for cosmetic reasons.
    """
    payload = {"script": script.model_dump(mode="json"), "post": post.model_dump(mode="json")}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ResearchStats(_Strict):
    """What research's fact filter did. A fact can trip several rules, so the per-rule counts
    can add up to more than the number of dropped facts."""

    proposed: int = Field(default=0, ge=0)  # facts the model offered
    kept: int = Field(default=0, ge=0)  # facts that passed every rule
    dropped_evidence: int = Field(default=0, ge=0)
    dropped_numbers: int = Field(default=0, ge=0)
    dropped_injection: int = Field(default=0, ge=0)
    dropped_names: int = Field(default=0, ge=0)
    dropped_overlap: int = Field(default=0, ge=0)
    dropped_negation: int = Field(default=0, ge=0)
    dropped_quantifier: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _kept_not_more_than_proposed(self) -> ResearchStats:
        if self.kept > self.proposed:
            raise ValueError(f"kept ({self.kept}) cannot exceed proposed ({self.proposed})")
        return self


class Checks(_Strict):
    claims_verified: bool = False
    # Digest of the exact script + post that verify checked (see content_digest).
    # Editing either afterwards changes the digest, so a stale "verified" can't pass.
    content_sha256: str = ""
    unsupported_claims: list[str] = Field(default_factory=list)
    blocked_terms_found: list[str] = Field(default_factory=list)
    # Which models made the semantic checks, and whether none of them wrote the script. Recorded so a
    # video checked by its own author (allowed only by explicit config) is not taken for an independent one.
    verifier_providers: list[str] = Field(default_factory=list)
    verifier_independent: bool = False


def _plain_relative(v: str, name: str) -> str:
    """Asset paths are relative to the job's asset directory: no absolute paths, no "..", no drive letters."""
    if v and (v.startswith(("/", "\\")) or ".." in v.replace("\\", "/").split("/") or ":" in v):
        raise ValueError(f"{name} must be a plain relative path, got {v!r}")
    return v


def _sha_or_empty(v: str, name: str) -> str:
    if v and not re.fullmatch(r"[0-9a-f]{64}", v):
        raise ValueError(f"{name} must be 64 lowercase hex characters")
    return v


class SceneAssets(_Strict):
    """Everything produced for one scene. images fills image_*, voice fills audio_*."""

    scene_id: int = Field(ge=1)
    image_file: str = ""
    image_sha256: str = ""
    image_provider: str = ""
    image_variant: int = Field(default=0, ge=0)  # bumped by `regen-scene` to get a different picture
    audio_file: str = ""
    # MEASURED length of the audio file. script.scenes[].duration_sec is only the plan.
    audio_duration_sec: float = Field(default=0.0, ge=0)

    @field_validator("image_file", "audio_file")
    @classmethod
    def _relative(cls, v: str, info: ValidationInfo) -> str:
        return _plain_relative(v, str(info.field_name))

    @field_validator("image_sha256")
    @classmethod
    def _sha(cls, v: str) -> str:
        return _sha_or_empty(v, "image_sha256")


class VideoProbe(_Strict):
    """What ffprobe found in the finished video (the evidence behind "rendered")."""

    width: int = Field(gt=0)
    height: int = Field(gt=0)
    fps: float = Field(gt=0)
    duration_sec: float = Field(gt=0)
    video_codec: str = Field(min_length=1)
    pix_fmt: str = Field(min_length=1)
    audio_codec: str = Field(min_length=1)
    size_bytes: int = Field(gt=0)


class Assets(_Strict):
    scenes: list[SceneAssets] = Field(default_factory=list)
    # The hook is spoken as the first line, so it has its own audio file and measured length.
    hook_audio_file: str = ""
    hook_audio_duration_sec: float = Field(default=0.0, ge=0)
    captions_file: str = ""
    preview_file: str = ""
    video: str = ""
    video_sha256: str = ""
    video_probe: VideoProbe | None = None

    @field_validator("hook_audio_file", "captions_file", "preview_file", "video")
    @classmethod
    def _relative(cls, v: str, info: ValidationInfo) -> str:
        return _plain_relative(v, str(info.field_name))

    @field_validator("video_sha256")
    @classmethod
    def _sha(cls, v: str) -> str:
        return _sha_or_empty(v, "video_sha256")

    @model_validator(mode="after")
    def _unique_scene_ids(self) -> Assets:
        ids = [s.scene_id for s in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError(f"assets.scenes has duplicate scene ids: {ids}")
        return self


class Review(_Strict):
    """A human's approval of ONE specific video for ONE specific script and post.

    It binds the video file's hash and the verified content digest, so any re-render or edit
    makes it stale (and the record invalid) instead of silently carrying over. M6's publish
    stage must see `is_approved(job)` before posting.
    """

    approved_video_sha256: str = ""
    approved_content_sha256: str = ""
    approved_at: AwareDatetime | None = None

    @field_validator("approved_video_sha256", "approved_content_sha256")
    @classmethod
    def _sha(cls, v: str, info: ValidationInfo) -> str:
        return _sha_or_empty(v, str(info.field_name))

    @model_validator(mode="after")
    def _all_or_nothing(self) -> Review:
        parts = [self.approved_video_sha256, self.approved_content_sha256, self.approved_at]
        if any(parts) and not all(parts):
            raise ValueError(
                "review needs approved_video_sha256, approved_content_sha256 and approved_at together"
            )
        return self


class Provenance(_Strict):
    llm_provider: str = ""
    image_provider: str = ""
    tts_provider: str = ""
    # The exact voice and its license string, so every video says what its narration came from.
    tts_voice: str = ""
    tts_voice_license: str = ""


class Publish(_Strict):
    # Empty media_id == "not published yet". Publish checks this first so a
    # retry can never post twice.
    media_id: str = ""
    published_at: AwareDatetime | None = None


class StageError(_Strict):
    stage: str = Field(min_length=1)
    message: str = Field(min_length=1)
    at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))
    # Set when retrying before this moment cannot help (e.g. a daily quota that resets at 00:00 UTC).
    retry_after: AwareDatetime | None = None
    # "verification": verify ran and the SCRIPT was judged wrong. Only a rewrite can help; retrying the
    # same script cannot. Anything else (outage, quota, bug) is "" and is retried as before.
    kind: Literal["", "verification"] = ""

    @model_validator(mode="before")
    @classmethod
    def _legacy_verification_failures(cls, data: object) -> object:
        """Errors saved before `kind` existed: a VerificationFailed message is a verdict on the script.

        Without this, such a job would be resumed and its unchanged script verified a second time.
        """
        if (
            isinstance(data, dict)
            and "kind" not in data
            and str(data.get("message", "")).startswith("VerificationFailed:")
        ):
            return {**data, "kind": "verification"}
        return data


MAX_REWRITE_NOTES = 8
MAX_NOTE_REASON_CHARS = 200
MAX_NOTE_TEXT_CHARS = 300


class RewriteNote(_Strict):
    """One thing the reviewer found wrong, given to the writer on a rewrite as data, never as instructions."""

    unit: str = Field(min_length=1, max_length=60)  # e.g. "scene:2:voiceover"
    offending_text: str = Field(max_length=MAX_NOTE_TEXT_CHARS)  # copied from the script by code
    fact_ids: list[str]
    reason: str = Field(min_length=1, max_length=MAX_NOTE_REASON_CHARS)


class Job(_Strict):
    schema_version: str = SCHEMA_VERSION
    # YYYY-MM-DD-NNN; the strict pattern also makes it safe as a filename.
    job_id: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}-\d{3}$")
    status: Status = Status.QUEUED
    # Set only when status == FAILED: the status the job held when it failed.
    # It is the one place `resume` may return to.
    failed_at_stage: Status | None = None
    topic: Topic
    facts: list[Fact] = Field(default_factory=list)
    research_stats: ResearchStats = Field(default_factory=ResearchStats)
    script: Script | None = None
    post: Post | None = None
    checks: Checks = Field(default_factory=Checks)
    assets: Assets = Field(default_factory=Assets)
    review: Review = Field(default_factory=Review)
    # Per-scene picture variant, bumped by `regen-scene`. Lives on the job (not in assets) so it
    # survives resume: it is an operator decision, not a stage output.
    image_variants: dict[int, int] = Field(default_factory=dict)
    provenance: Provenance = Field(default_factory=Provenance)
    publish: Publish = Field(default_factory=Publish)
    errors: list[StageError] = Field(default_factory=list)
    # Times each stage has actually run (success or failure), keyed by stage name.
    # run_stage increments it; resume() refuses once the failed stage hits the limit,
    # so a job that fails identically every time can't loop on free-tier quota forever.
    attempts: dict[str, int] = Field(default_factory=dict)
    # Times verify rejected the script and write_script was run again. Capped by the orchestrator
    # (orchestrator.max_rewrites); it is separate from `attempts`, which bounds only transient retries.
    rewrites: int = Field(default=0, ge=0)
    # What the reviewer objected to, for the next write_script. Only exists between a rewrite starting and
    # the new script being written (write_script clears it).
    rewrite_feedback: list[RewriteNote] = Field(default_factory=list, max_length=MAX_REWRITE_NOTES)
    # content_digest of every script verify rejected, so a rewrite cannot hand the same text back.
    rejected_digests: list[str] = Field(default_factory=list)

    @field_validator("rejected_digests")
    @classmethod
    def _digests_are_sha256(cls, v: list[str]) -> list[str]:
        for d in v:
            _sha_or_empty(d, "rejected_digests entry")
            if not d:
                raise ValueError("rejected_digests entries must not be empty")
        return v

    @field_validator("attempts")
    @classmethod
    def _attempts_non_negative(cls, v: dict[str, int]) -> dict[str, int]:
        if any(n < 0 for n in v.values()):
            raise ValueError("attempts counts must be >= 0")
        return v

    @field_validator("schema_version")
    @classmethod
    def _known_version(cls, v: str) -> str:
        if v != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version {v!r}; this code reads {SCHEMA_VERSION!r}")
        return v

    @model_validator(mode="after")
    def _references_resolve(self) -> Job:
        fact_ids = [f.id for f in self.facts]
        if len(fact_ids) != len(set(fact_ids)):
            raise ValueError(f"fact ids must be unique, got {fact_ids}")

        if self.script:
            known = set(fact_ids)
            for scene in self.script.scenes:
                missing = [fid for fid in scene.fact_ids if fid not in known]
                if missing:
                    raise ValueError(f"scene {scene.id} cites unknown fact ids {missing}")
        return self

    def _unrendered_parts(self) -> list[str]:
        """What is still missing for the record to honestly claim "rendered"."""
        a, missing = self.assets, []
        for name in ("video", "video_sha256", "captions_file"):
            if not getattr(a, name):
                missing.append(f"assets.{name}")
        if a.video_probe is None:
            missing.append("assets.video_probe")
        if not a.hook_audio_file or a.hook_audio_duration_sec <= 0:
            missing.append("hook audio")
        planned = {s.id for s in self.script.scenes} if self.script else set()
        by_id = {s.scene_id: s for s in a.scenes}
        if set(by_id) != planned:
            missing.append(f"assets.scenes for scenes {sorted(planned)} (have {sorted(by_id)})")
        for sid, sa in sorted(by_id.items()):
            if not sa.image_file or not sa.audio_file or sa.audio_duration_sec <= 0:
                missing.append(f"scene {sid} image/audio")
        return missing

    @model_validator(mode="after")
    def _approval_matches_what_is_rendered(self) -> Job:
        r = self.review
        if r.approved_video_sha256 and (
            r.approved_video_sha256 != self.assets.video_sha256
            or r.approved_content_sha256 != self.checks.content_sha256
        ):
            raise ValueError(
                "review approval is stale: the video or the verified content changed after approval "
                "(re-render clears it; approve again after watching the new video)"
            )
        return self

    @model_validator(mode="after")
    def _status_matches_data(self) -> Job:
        """RULE: a status may only claim what the record can back up.

        Stops a buggy stage from advancing a job (e.g. to `verified`) without
        having done the work. A FAILED job is judged by the stage it failed at.
        """
        if self.status is Status.FAILED:
            failed_at = self.failed_at_stage
            if failed_at is None or failed_at not in _STATUS_ORDER[:-1]:
                raise ValueError(
                    "status 'failed' requires failed_at_stage set to the status the job "
                    f"held when it failed (queued..rendered), got {failed_at!r}"
                )
            effective = failed_at
        else:
            if self.failed_at_stage is not None:
                raise ValueError("failed_at_stage may only be set when status is 'failed'")
            effective = self.status

        rank = status_rank(effective)
        label = effective.value if effective is self.status else f"failed at {effective.value}"
        # --- required data: what this status claims is done ---
        if rank >= status_rank(Status.RESEARCHED):
            if not self.facts:
                raise ValueError(f"status {label!r} requires facts")
            if not (self.topic.source_text_file and self.topic.source_sha256):
                raise ValueError(f"status {label!r} requires topic.source_text_file and source_sha256")
        if rank >= status_rank(Status.SCRIPTED) and (self.script is None or self.post is None):
            raise ValueError(f"status {label!r} requires script and post")
        if rank >= status_rank(Status.VERIFIED) and self.script and self.post:
            c = self.checks
            if not c.claims_verified or c.unsupported_claims or c.blocked_terms_found:
                raise ValueError(
                    f"status {label!r} requires claims_verified=True "
                    "with no unsupported claims or blocked terms"
                )
            if c.content_sha256 != content_digest(self.script, self.post):
                raise ValueError(
                    f"status {label!r} requires checks.content_sha256 to match the current "
                    "script and post: they changed after verification (re-run verify)"
                )
        if rank >= status_rank(Status.RENDERED):
            missing = self._unrendered_parts()
            if missing:
                raise ValueError(
                    f"status {label!r} requires a complete render; missing: {'; '.join(missing)}"
                )
        if self.status is Status.PUBLISHED and not self.publish.media_id:
            raise ValueError("status 'published' requires publish.media_id")

        # --- no stale data: a live job below a stage must not carry that stage's
        # "done" markers left over from an earlier attempt. A FAILED job is
        # exempt: the stage that failed may have left partial output (e.g.
        # research saved the source text, then died before extracting facts),
        # and resume() is what clears it. ---
        if self.status is Status.FAILED:
            return self
        if rank < status_rank(Status.RESEARCHED) and (
            self.topic.source_text_file or self.topic.source_sha256
        ):
            raise ValueError(f"status {label!r} but topic source text is present (stale; clear it)")
        if rank < status_rank(Status.SCRIPTED) and (self.script or self.post):
            raise ValueError(f"status {label!r} but script/post are present (stale; clear them)")
        if rank >= status_rank(Status.SCRIPTED) and self.rewrite_feedback:
            raise ValueError(f"status {label!r} but rewrite_feedback is still set (write_script clears it)")
        if rank < status_rank(Status.VERIFIED) and self.checks.claims_verified:
            raise ValueError(f"status {label!r} but checks.claims_verified is True (stale; clear checks)")
        if rank < status_rank(Status.RENDERED) and self.assets.video:
            raise ValueError(f"status {label!r} but assets.video is present (stale; clear assets)")
        return self


# Which status first requires each section. resume() clears every section whose
# owner is after the stage being retried.
_SECTION_OWNER: dict[str, Status] = {
    "facts": Status.RESEARCHED,
    "research_stats": Status.RESEARCHED,
    "script": Status.SCRIPTED,
    "post": Status.SCRIPTED,
    "checks": Status.VERIFIED,
    "assets": Status.RENDERED,
    "review": Status.RENDERED,
}
# Fields inside topic that belong to the research stage, not select_topic.
_RESEARCH_TOPIC_FIELDS = ("retrieved_at", "source_text_file", "source_sha256")
# provenance is split: each provider field belongs to a different stage.
_PROVENANCE_OWNER: dict[str, Status] = {
    "llm_provider": Status.SCRIPTED,
    "image_provider": Status.RENDERED,
    "tts_provider": Status.RENDERED,
    "tts_voice": Status.RENDERED,
    "tts_voice_license": Status.RENDERED,
}


def is_allowed_transition(old: Job, new: Job) -> bool:
    """Pure rule (no I/O) for whether `old` may be replaced by `new`.

    The file store and the future hosted-DB store both call this.
    - same status: always fine (idempotent re-run); published is frozen
    - one step forward on the happy path
    - to FAILED, recording the status it failed at
    - out of FAILED, only back to failed_at_stage (see `resume`)
    """
    if old.status is Status.PUBLISHED:
        return new.status is Status.PUBLISHED
    if new.status is old.status:
        return new.failed_at_stage == old.failed_at_stage
    if new.status is Status.FAILED:
        return new.failed_at_stage is old.status
    if (
        old.status is Status.FAILED
        and old.failed_at_stage is Status.SCRIPTED
        and new.status is Status.RESEARCHED
    ):
        # A rewrite: verify judged the script wrong, so the job goes BACK to write_script. Allowed only for
        # that failure kind and only counted (rewrites + 1); the data rules force script/post/checks cleared.
        return bool(old.errors) and old.errors[-1].kind == "verification" and new.rewrites == old.rewrites + 1
    if old.status is Status.FAILED:
        return new.status is old.failed_at_stage
    if old.status is Status.RENDERED and new.status is Status.VERIFIED:
        # Operator re-render (see `rerender`). The data rules already force the old video and any
        # approval to be cleared on the new record, so this cannot smuggle a stale approval through.
        return True
    return status_rank(new.status) == status_rank(old.status) + 1


class TooManyAttempts(ValueError):
    """The failed stage has already run `max_attempts` times; retrying would just repeat the failure."""


def resume(job: Job, max_attempts: int = 3) -> Job:
    """Return a FAILED job ready to retry from failed_at_stage.

    One rule: everything produced by stages after failed_at_stage is cleared,
    including the failed stage's own partial output, so a retry never builds on
    (or is confused by) a half-finished earlier attempt. Stages stay idempotent
    by checking files on disk (deterministic names), not these pointers.
    publish is never touched: a recorded media_id must survive any resume.
    """
    failed_at = job.failed_at_stage
    if job.status is not Status.FAILED or failed_at is None:
        raise ValueError(f"only failed jobs can resume, job is {job.status.value!r}")
    stage = job.errors[-1].stage if job.errors else ""
    if stage and job.attempts.get(stage, 0) >= max_attempts:
        raise TooManyAttempts(
            f"stage {stage!r} has run {job.attempts[stage]} times (max {max_attempts}); "
            "fix the cause first (see errors[]) or raise max_attempts"
        )
    keep = status_rank(failed_at)
    data = job.model_dump()

    for section, owner in _SECTION_OWNER.items():
        if status_rank(owner) > keep:
            default = Job.model_fields[section].get_default(call_default_factory=True)
            data[section] = default.model_dump() if isinstance(default, BaseModel) else default

    if keep < status_rank(Status.RESEARCHED):
        for name in _RESEARCH_TOPIC_FIELDS:
            data["topic"][name] = Topic.model_fields[name].get_default()

    for name, owner in _PROVENANCE_OWNER.items():
        if status_rank(owner) > keep:
            data["provenance"][name] = ""

    data["status"] = failed_at
    data["failed_at_stage"] = None
    return Job.model_validate(data)


class RewriteRefused(ValueError):
    """The job may not be rewritten: cap reached, not a verification failure, or nothing to fix."""


def begin_rewrite(job: Job, notes: list[RewriteNote], max_rewrites: int) -> Job:
    """Send a script that verify rejected back to write_script, with the reviewer's notes.

    Clears everything the old script produced (script, post, checks, the writer's name) so no old
    verification can survive; the new script must pass every verify layer again. The rejected content's
    digest is remembered so the writer cannot return it unchanged. write_script and verify attempt
    counters start again, so the per-stage cap bounds only transient retries; `rewrites` bounds this.
    """
    last = job.errors[-1] if job.errors else None
    if job.status is not Status.FAILED or job.failed_at_stage is not Status.SCRIPTED:
        raise RewriteRefused(f"only a verification failure can be rewritten, not {job.status.value!r}")
    if last is None or last.kind != "verification" or job.script is None or job.post is None:
        raise RewriteRefused("the last failure was not a verification failure; a rewrite would not help")
    if job.rewrites >= max_rewrites:
        raise RewriteRefused(f"already rewritten {job.rewrites} time(s) (max {max_rewrites})")
    data = job.model_dump()
    for section, owner in _SECTION_OWNER.items():
        if status_rank(owner) > status_rank(Status.RESEARCHED):
            default = Job.model_fields[section].get_default(call_default_factory=True)
            data[section] = default.model_dump() if isinstance(default, BaseModel) else default
    for name, owner in _PROVENANCE_OWNER.items():
        if status_rank(owner) > status_rank(Status.RESEARCHED):
            data["provenance"][name] = ""
    data.update(
        status=Status.RESEARCHED,
        failed_at_stage=None,
        rewrites=job.rewrites + 1,
        rewrite_feedback=[n.model_dump() for n in notes[:MAX_REWRITE_NOTES]],
        rejected_digests=[*job.rejected_digests, content_digest(job.script, job.post)],
        attempts={k: v for k, v in job.attempts.items() if k not in ("write_script", "verify")},
    )
    return Job.model_validate(data)


def is_approved(job: Job) -> bool:
    """True only if a human approved THIS video for THIS verified content. M6's publish requires it."""
    r = job.review
    return bool(
        r.approved_video_sha256
        and r.approved_video_sha256 == job.assets.video_sha256
        and r.approved_content_sha256 == job.checks.content_sha256
    )


def rerender(job: Job, scene: int | None = None) -> Job:
    """Send a verified or rendered job back to the pre-render state so images/voice/assemble run again.

    Clears assets and the approval. With `scene`, also bumps that scene's image variant, so the
    images stage requests a different picture for it; every other scene's picture is found again by
    its deterministic filename, so only the regenerated scene spends image quota.
    """
    if job.status not in (Status.VERIFIED, Status.RENDERED):
        raise ValueError(f"only verified or rendered jobs can be re-rendered, job is {job.status.value!r}")
    data = job.model_dump()
    data["status"] = Status.VERIFIED
    data["assets"] = Assets().model_dump()
    data["review"] = Review().model_dump()
    data["provenance"]["image_provider"] = ""
    data["provenance"]["tts_provider"] = ""
    data["provenance"]["tts_voice"] = ""
    data["provenance"]["tts_voice_license"] = ""
    if scene is not None:
        assert job.script is not None
        if scene not in {s.id for s in job.script.scenes}:
            raise ValueError(f"scene {scene} does not exist (scenes: {[s.id for s in job.script.scenes]})")
        variants = dict(job.image_variants)
        variants[scene] = variants.get(scene, 0) + 1
        data["image_variants"] = variants
    return Job.model_validate(data)
