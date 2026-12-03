"""Shapes the LLM must return. Deliberately separate from the Job models:

the model never assigns ids, status, credit or the AI label. Code does that,
so a confused model can't corrupt the record's structure.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from reelfactory.models import Scene


class _LLMOut(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class FactDraft(_LLMOut):
    text: str = Field(min_length=1)
    evidence: str = Field(min_length=1)


class FactList(_LLMOut):
    facts: list[FactDraft] = Field(min_length=1)


class ScriptDraft(_LLMOut):
    hook: str = Field(min_length=1)
    scenes: list[Scene] = Field(min_length=1)
    post_caption: str = Field(min_length=1)
    hashtags: list[str] = Field(min_length=1, max_length=10)

    @field_validator("hashtags")
    @classmethod
    def _tidy_hashtags(cls, tags: list[str]) -> list[str]:
        out = []
        for t in tags:
            t = "#" + t.strip().lstrip("#").replace(" ", "")
            if len(t) > 1 and t not in out:
                out.append(t)
        if not out:
            raise ValueError("hashtags must contain at least one non-empty tag")
        return out


class ClaimVerdict(_LLMOut):
    unit: str = Field(min_length=1)  # which text the claim came from, e.g. "scene:2:voiceover"
    claim: str = Field(min_length=1)
    supported: bool
    # A supported claim must point at a fact and quote it; code re-checks the quote.
    fact_id: str = ""
    quote: str = ""
    reason: str = ""


class ClaimVerdicts(_LLMOut):
    verdicts: list[ClaimVerdict] = Field(min_length=1)
