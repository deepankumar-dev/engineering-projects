"""write_script: facts -> script + post.

The LLM sees only the validated facts (never the raw article), so it has no
new information to inject. Credit and the AI label are set by code.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from reelfactory.blocklist import blocked_terms_for, find_blocked
from reelfactory.grounding import check_units, image_prompt_problem, units_from
from reelfactory.imageprompt import max_scene_prompt_chars
from reelfactory.models import DURATION_TOLERANCE, Job, Post, Script, Status, content_digest, status_rank
from reelfactory.prompts import render
from reelfactory.providers.llm.base import LLMProvider, generate_structured
from reelfactory.rewrite import feedback_block
from reelfactory.schemas import ScriptDraft
from reelfactory.settings import Settings
from reelfactory.stages.runner import evolve
from reelfactory.style import Style, load_style

# Rough pacing for a Reel: 3-6 s per scene -> scene-count range from the target.
_MIN_SCENE_SEC, _MAX_SCENE_SEC = 3.0, 6.0


def source_credit(job: Job) -> str:
    # Wikipedia text is CC BY-SA, so attribution is required. Built here, not by
    # the LLM, so it is always present and always correct.
    return (
        f"Based on the Wikipedia article '{job.topic.title}' ({job.topic.source_url}), "
        "CC BY-SA 4.0. Images are AI-generated."
    )


def _build_script(draft: ScriptDraft, job: Job, settings: Settings) -> Script:
    return Script.model_validate(
        {
            "language": "en",
            "target_duration_sec": settings.target_duration_sec,
            "hook": draft.hook,
            "scenes": [s.model_dump() for s in draft.scenes],
        }
    )


def write_script(
    job: Job,
    *,
    providers: Sequence[LLMProvider],
    settings: Settings,
    style: Style | None = None,
) -> Job:
    if status_rank(job.status) >= status_rank(Status.SCRIPTED):
        return job  # idempotent
    if job.status is not Status.RESEARCHED:
        raise RuntimeError(f"write_script needs a researched job, got {job.status.value!r}")

    target = settings.target_duration_sec
    # scene prompt + style suffix (+ a regen hint) must fit the image provider's prompt limit
    max_image_prompt = max_scene_prompt_chars(
        settings.images.max_prompt_chars,
        (style or load_style()).image_style_suffix,
        settings.images.variant_hints,
    )
    prompt = render(
        "write_script",
        title=job.topic.title,
        facts=json.dumps([{"id": f.id, "text": f.text} for f in job.facts], ensure_ascii=False, indent=1),
        feedback_block=feedback_block(job.rewrite_feedback),
        target_duration=f"{target:g}",
        dur_low=f"{target * (1 - DURATION_TOLERANCE):g}",
        dur_high=f"{target * (1 + DURATION_TOLERANCE):g}",
        min_scenes=max(2, round(target / _MAX_SCENE_SEC)),
        max_scenes=max(3, round(target / _MIN_SCENE_SEC)),
        max_image_prompt=max_image_prompt,
    )
    known = {f.id for f in job.facts}
    blocked_terms = blocked_terms_for(settings)

    def check(draft: ScriptDraft) -> None:
        # Same rules the Job enforces, run here so a violation becomes retry feedback.
        for scene in draft.scenes:
            unknown = [fid for fid in scene.fact_ids if fid not in known]
            if unknown:
                raise ValueError(
                    f"scene {scene.id} cites unknown fact ids {unknown}; valid ids: {sorted(known)}"
                )
        script = _build_script(draft, job, settings)  # raises on bad durations / duplicate scene ids
        # Numbers and names in the hook, voiceovers and captions must come from the cited facts'
        # evidence, and the hook / post caption may use only facts some scene cites. Same check
        # verify runs, so the writer gets the feedback now instead of the job failing later.
        candidate_post = Post(
            caption=draft.post_caption,
            hashtags=draft.hashtags,
            ai_label=True,
            source_credit=source_credit(job),
        )
        grounding = check_units(units_from(script, candidate_post), job.facts, job.topic.title)
        if grounding:
            raise ValueError(
                "text is not supported by the facts the scenes cite: "
                + "; ".join(grounding[:5])
                + ". The hook and post_caption may use only facts that some scene cites."
            )
        if content_digest(script, candidate_post) in job.rejected_digests:
            raise ValueError(
                "this script is identical to one the reviewer already rejected; change the rejected text"
            )
        # Same image-prompt rules verify enforces, so a violation is fixed here by retry
        # feedback instead of failing the whole job later.
        for scene in draft.scenes:
            why = image_prompt_problem(scene.image_prompt, settings.verify.allowed_capitalized)
            hits = find_blocked(scene.image_prompt, blocked_terms)
            too_long = (
                f"{len(scene.image_prompt)} characters; at most {max_image_prompt}"
                if len(scene.image_prompt) > max_image_prompt
                else None
            )
            reasons = [r for r in (why, f"blocked terms {hits}" if hits else None, too_long) if r]
            if reasons:
                raise ValueError(f"scene {scene.id} image_prompt: {'; '.join(reasons)}")

    draft, provider = generate_structured(
        providers,
        prompt,
        ScriptDraft,
        max_retries=settings.llm.max_retries,
        timeout_sec=settings.llm.timeout_sec,
        check=check,
    )
    script = _build_script(draft, job, settings)
    post = Post(
        caption=draft.post_caption,
        hashtags=draft.hashtags,
        ai_label=True,
        source_credit=source_credit(job),
    )
    provenance = {**job.provenance.model_dump(), "llm_provider": provider}
    return evolve(
        job,
        status=Status.SCRIPTED,
        script=script.model_dump(),
        post=post.model_dump(),
        provenance=provenance,
        rewrite_feedback=[],  # used up: the new script is judged on its own
    )
