"""Small helpers shared by the images and voice stages."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from reelfactory.models import Job


def merge_scene_assets(job: Job, updates: Mapping[int, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Scene assets in script order, with `updates` (scene id -> fields) applied on top of what exists.

    Both stages fill different fields of the same scene record, so each one merges instead of replacing.
    """
    assert job.script is not None
    by_id = {s.scene_id: s.model_dump() for s in job.assets.scenes}
    for scene_id, fields in updates.items():
        by_id.setdefault(scene_id, {"scene_id": scene_id}).update(fields)
    return [by_id[s.id] for s in job.script.scenes if s.id in by_id]


def short_hash(*parts: object) -> str:
    """First 16 hex characters of a SHA-256 over the parts (the deterministic part of a file name)."""
    h = hashlib.sha256()
    for part in parts:
        h.update(str(part).encode("utf-8"))
        h.update(b"\x1f")  # separator, so ("ab", "c") and ("a", "bc") differ
    return h.hexdigest()[:16]


# A job is pinned to the provider that made its first picture / first clip. The pin is a small text file
# next to the job's assets, so it survives `resume` (which clears the job's asset POINTERS but not files).


def read_pin(path: Path) -> str | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8").strip()
    return text or None


def write_pin(path: Path, value: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(value, encoding="utf-8")
    os.replace(tmp, path)
