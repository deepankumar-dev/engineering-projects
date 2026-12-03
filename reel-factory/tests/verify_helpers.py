"""Fixtures for the verify tests: a grounded SCRIPTED job, and a verifier that always says yes."""

from __future__ import annotations

import json
import re
from typing import Any

from reelfactory.grounding import build_units
from reelfactory.models import Job
from reelfactory.store import JobStore

JOB_ID = "2026-10-14-001"
VERIFY_SOURCE = (
    "Kintsugi is the Japanese art of repairing pottery with lacquer dusted or mixed with powdered gold. "
    "It is closely tied to Japanese aesthetics and the idea of wabi-sabi in ceramics. "
    + " ".join(f"Padding sentence number {i} keeps the article comfortably long." for i in range(1, 60))
)
F1_QUOTE = "repairing pottery with lacquer dusted or mixed with powdered gold"
F2_QUOTE = "closely tied to Japanese aesthetics and the idea of wabi-sabi"
QUOTES = {"f1": F1_QUOTE, "f2": F2_QUOTE}


def job_dict(store: JobStore, source: str | None = None) -> dict[str, Any]:
    rel, sha = store.save_source(JOB_ID, source or VERIFY_SOURCE)
    return {
        "job_id": JOB_ID,
        "status": "scripted",
        "topic": {
            "title": "Kintsugi",
            "source_url": "https://en.wikipedia.org/wiki/Kintsugi",
            "retrieved_at": "2026-10-14T06:00:00+00:00",
            "source_text_file": rel,
            "source_sha256": sha,
        },
        "facts": [
            {
                "id": "f1",
                "text": "Kintsugi repairs broken pottery using lacquer and powdered gold.",
                "evidence": F1_QUOTE,
            },
            {
                "id": "f2",
                "text": "The technique is tied to Japanese aesthetics and wabi-sabi.",
                "evidence": F2_QUOTE,
            },
        ],
        "script": {
            "language": "en",
            "target_duration_sec": 20,
            "hook": "What if a crack made something more valuable?",
            "scenes": [
                {
                    "id": 1,
                    "voiceover": "Kintsugi mends broken pottery with gold.",
                    "caption": "Mended with gold",
                    "image_prompt": "a cracked ceramic bowl with golden seams, soft light, flat illustration",
                    "fact_ids": ["f1"],
                    "duration_sec": 10,
                },
                {
                    "id": 2,
                    "voiceover": "It is rooted in Japanese aesthetics.",
                    "caption": "Japanese aesthetics",
                    "image_prompt": "a quiet tea room, watercolor style",
                    "fact_ids": ["f2"],
                    "duration_sec": 10,
                },
            ],
        },
        "post": {
            "caption": "The story behind kintsugi.",
            "hashtags": ["#kintsugi"],
            "ai_label": True,
            "source_credit": "Based on https://en.wikipedia.org/wiki/Kintsugi, CC BY-SA 4.0",
        },
        "provenance": {"llm_provider": "writer-model"},
    }


def make_verify_job(store: JobStore, edit: Any = None, source: str | None = None) -> Job:
    """Save and return a consistent SCRIPTED job. `edit(dict)` may tweak the dict before validation."""
    d = job_dict(store, source)
    if edit:
        edit(d)
    job = Job.model_validate(d)
    store.save(job)
    return job


def good_verdicts(job: Job, *, drop: tuple[str, ...] = (), extra: list[dict[str, Any]] | None = None) -> str:
    """A verifier answer supporting every unit with a valid quote (the 'asleep verifier')."""
    verdicts: list[dict[str, Any]] = []
    for u in build_units(job):
        if u.id in drop:
            continue
        fid = u.fact_ids[0]
        verdicts.append({"unit": u.id, "claim": "c", "supported": True, "fact_id": fid, "quote": QUOTES[fid]})
    verdicts += extra or []
    return json.dumps({"verdicts": verdicts})


def good_fact_verdicts(fact_id: str) -> str:
    """Per-fact verifier answer: supported, quoting the fact's own evidence."""
    return json.dumps(
        {
            "verdicts": [
                {
                    "unit": f"fact:{fact_id}",
                    "claim": "c",
                    "supported": True,
                    "fact_id": fact_id,
                    "quote": QUOTES[fact_id],
                }
            ]
        }
    )


class Verifier:
    """Fake LLM that routes by prompt kind, so tests don't depend on call order.

    Scene prompts (the hook / voiceover / caption check) consume `scene` responses in order;
    per-fact prompts consume `facts[fact_id]` responses in order. Anything not scripted is a
    clean "everything supported with a valid quote" answer (the 'asleep verifier').
    An Exception item is raised as a provider failure.
    """

    def __init__(
        self,
        job: Job,
        scene: list[Any] | None = None,
        facts: dict[str, list[Any]] | None = None,
        name: str = "fake",
    ) -> None:
        self.name = name
        self.job = job
        self._scene = list(scene or [])
        self._facts = {k: list(v) for k, v in (facts or {}).items()}
        self.prompts: list[str] = []

    @property
    def scene_prompts(self) -> list[str]:
        return [p for p in self.prompts if "unit id: fact:" not in p]

    @property
    def fact_prompts(self) -> list[str]:
        return [p for p in self.prompts if "unit id: fact:" in p]

    def generate(self, prompt: str, timeout_sec: float) -> str:
        self.prompts.append(prompt)
        m = re.search(r"unit id: fact:(\w+)", prompt)
        if m:
            queue = self._facts.get(m.group(1), [])
            item = queue.pop(0) if queue else good_fact_verdicts(m.group(1))
        else:
            item = self._scene.pop(0) if self._scene else good_verdicts(self.job)
        if isinstance(item, Exception):
            raise item
        return str(item)
