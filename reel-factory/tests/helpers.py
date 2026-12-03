"""Fakes shared by the M2 tests. No network anywhere."""

from __future__ import annotations

import json
from typing import Any

from reelfactory.providers.llm.base import LLMError

SENTENCES = [
    f"Sentence {i} says the craft spread to a new town in the year {1400 + i}, according to the records."
    for i in range(1, 41)
]
ARTICLE_TEXT = "\n".join(SENTENCES)  # ~4000 chars, above the 3000 minimum


class FakeLLM:
    """Returns scripted responses in order; an Exception item is raised as a provider failure."""

    def __init__(self, responses: list[str | Exception], name: str = "fake") -> None:
        self.name = name
        self._responses = list(responses)
        self.prompts: list[str] = []

    def generate(self, prompt: str, timeout_sec: float) -> str:
        self.prompts.append(prompt)
        if not self._responses:
            raise LLMError("fake provider ran out of responses")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def fact_json(n: int, *, bad: tuple[int, ...] = ()) -> str:
    """FactList JSON with n facts; indexes in `bad` get invented evidence."""
    facts = []
    for i in range(1, n + 1):
        year = 1400 + i
        evidence = SENTENCES[i - 1]
        if i in bad:
            evidence = f"An invented sentence number {i} that is nowhere in the article text at all."
        facts.append({"text": f"The craft reached a new town in {year}.", "evidence": evidence})
    return json.dumps({"facts": facts})


def script_json(
    *,
    fact_ids: tuple[str, ...] = ("f1", "f2"),
    durations: tuple[float, ...] = (10, 10),
    image_prompt: str = "a quiet workshop, flat illustration",
    hook: str = "A hook.",
    post_caption: str = "A caption.",
) -> str:
    scenes: list[dict[str, Any]] = []
    for i, d in enumerate(durations, start=1):
        scenes.append(
            {
                "id": i,
                "voiceover": f"Scene {i} voiceover.",
                "caption": f"Scene {i}",
                "image_prompt": image_prompt,
                "fact_ids": [fact_ids[(i - 1) % len(fact_ids)]],
                "duration_sec": d,
            }
        )
    return json.dumps(
        {"hook": hook, "scenes": scenes, "post_caption": post_caption, "hashtags": ["craft", "#history"]}
    )


def api_response(text: str, *, title: str = "Kintsugi", **page_extra: Any) -> dict[str, Any]:
    page = {"pageid": 1, "title": title, "fullurl": f"https://en.wikipedia.org/wiki/{title}", "extract": text}
    page.update(page_extra)
    return {"query": {"pages": [page]}}


def fetcher_returning(data: dict[str, Any]):  # type: ignore[no-untyped-def]
    calls: list[tuple[str, dict[str, str]]] = []

    def fetch(url: str, params: dict[str, str]) -> dict[str, Any]:
        calls.append((url, params))
        return data

    fetch.calls = calls  # type: ignore[attr-defined]
    return fetch
