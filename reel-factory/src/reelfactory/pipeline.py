"""The ordered stage list, shared by the `run` command and the orchestrator."""

from __future__ import annotations

from reelfactory.models import Job, Status, status_rank

# (stage name, the `--through` word that stops after it). voice and images do not change the job's status
# (it stays "verified" until assemble renders), so their words are not statuses.
# voice runs BEFORE images on purpose: it is free and checks the video length, so a script that is too long
# fails before any image quota is spent.
STAGES = (
    ("research", "researched"),
    ("write_script", "scripted"),
    ("verify", "verified"),
    ("voice", "voice"),
    ("images", "images"),
    ("assemble", "rendered"),
)


def already_done(job: Job, name: str, through: str) -> bool:
    if name in ("voice", "images"):  # idempotent stages: done once the video is rendered
        return status_rank(job.status) >= status_rank(Status.RENDERED)
    return status_rank(job.status) >= status_rank(Status(through))
