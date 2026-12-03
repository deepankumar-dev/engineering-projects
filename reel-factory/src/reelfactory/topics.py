"""select_topic: the next topic comes from a list YOU curate, never from a model.

config/topics.yaml:
    denylist_terms: [murder, ...]     # a word or phrase here in an entry's title, URL or tags skips it
    topics:
      - {title: Kintsugi, url: "https://en.wikipedia.org/wiki/Kintsugi", tags: [craft]}

"Used" is read from the job store (every existing job's source URL, whatever its status), so there is no
second record to drift out of sync and a failed topic is not silently retried as a new job.

LIMIT: the denylist only sees what the entry says (title, URL, tags). It cannot know what an article
contains; the human who curates the list is the real safety check.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote, urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from reelfactory.models import Job, Topic
from reelfactory.store import JobStore


class TopicsError(Exception):
    """The topics file is missing or malformed. Fail closed: no topic is chosen."""


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1)
    url: str
    tags: list[str] = Field(default_factory=list)


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid")
    denylist_terms: list[str] = Field(min_length=1)  # an empty denylist is almost certainly a mistake
    topics: list[_Entry] = Field(default_factory=list)


def url_key(url: str) -> str:
    """Comparable form of a URL: host + decoded path, lowercase, no trailing slash, no query/fragment."""
    p = urlparse(url)
    return f"{(p.hostname or '').lower()}{unquote(p.path).rstrip('/')}".lower()


def denied_by(entry: _Entry, terms: list[str]) -> str | None:
    """The first denylist term found (as a whole word or phrase) in the entry's title, URL or tags."""
    text = " ".join([entry.title, unquote(urlparse(entry.url).path).replace("_", " "), *entry.tags]).lower()
    for term in terms:
        t = term.strip().lower()
        if t and re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text):
            return term
    return None


def load_topics(path: Path) -> _File:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        parsed = _File.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError) as e:
        raise TopicsError(f"cannot use topics file {path}: {type(e).__name__}: {str(e)[:300]}") from e
    seen: set[str] = set()
    for entry in parsed.topics:
        try:
            Topic(title=entry.title, source_url=entry.url)  # the same URL rules every job must pass
        except ValidationError as e:
            raise TopicsError(f"topic {entry.title!r}: {e.errors()[0]['msg']}") from e
        key = url_key(entry.url)
        if key in seen:
            raise TopicsError(f"topic {entry.title!r} appears twice in {path}")
        seen.add(key)
    return parsed


def next_topic(store: JobStore, path: Path) -> tuple[_Entry | None, list[str]]:
    """First unused, not-denied entry in file order, plus a note for every entry that was skipped."""
    parsed = load_topics(path)
    used = {url_key(store.load(i).topic.source_url) for i in store.list_ids()}
    notes: list[str] = []
    for entry in parsed.topics:
        if url_key(entry.url) in used:
            continue
        if (term := denied_by(entry, parsed.denylist_terms)) is not None:
            notes.append(f"skipped {entry.title!r}: denylist term {term!r}")
            continue
        return entry, notes
    return None, notes


def select_topic(store: JobStore, path: Path) -> tuple[Job | None, list[str]]:
    """Create and save a queued job for the next topic; (None, notes) when the list is used up."""
    entry, notes = next_topic(store, path)
    if entry is None:
        return None, notes
    job = Job.model_validate(
        {"job_id": store.next_job_id(), "topic": {"title": entry.title, "source_url": entry.url}}
    )
    store.save(job)
    return job, notes
