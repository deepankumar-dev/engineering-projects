"""images: one validated picture per scene, from ONE provider.

Rules this stage enforces:
- A video's pictures all come from one provider. The first picture decides (the provider list is only a
  fallback ORDER for that first picture); the choice is pinned in `images/PROVIDER`. If the pinned provider
  fails later, the stage FAILS and can be resumed: pictures already on disk are found again by name and
  cost nothing. Another provider is never used to fill the gap.
- A DAILY quota error fails at once with `retry_after` recorded (no backoff; see providers/http.py).
- Pictures are named `img_<sha16>.png` from (final prompt, size, variant). The provider is deliberately NOT
  in the name, so `regen-scene N` (which bumps N's variant) re-requests only scene N.
- Every prompt is checked BEFORE any request, so a bad prompt never spends quota.
- Provider bytes are sniffed, validated and re-encoded to PNG (imaging.normalize_image).
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from reelfactory import media
from reelfactory.blocklist import blocked_terms_for, find_blocked
from reelfactory.grounding import image_prompt_problem
from reelfactory.imageprompt import compose_prompt
from reelfactory.imaging import ImageRejected, normalize_image, validate_image
from reelfactory.models import Job, Status, status_rank
from reelfactory.providers.image.base import ImageError, ImageProvider, QuotaExhausted
from reelfactory.settings import Settings
from reelfactory.stages.mediautil import merge_scene_assets, read_pin, short_hash, write_pin
from reelfactory.stages.runner import evolve
from reelfactory.store import JobStore
from reelfactory.style import Style

log = logging.getLogger("reelfactory.images")


class ImagesError(Exception):
    """The pictures could not be produced (bad prompt, no usable provider, provider failure)."""


@dataclass(frozen=True)
class Planned:
    scene_id: int
    prompt: str  # the final text sent to the provider
    variant: int
    rel: str  # path inside the job's asset directory


def plan_images(job: Job, settings: Settings, style: Style, blocked_terms: list[str]) -> list[Planned]:
    """Final prompt and file name for every scene. Raises (before any request) if a prompt is not allowed."""
    assert job.script is not None
    cfg = settings.images
    plan, problems = [], []
    for scene in job.script.scenes:
        variant = job.image_variants.get(scene.id, 0)
        prompt = compose_prompt(scene.image_prompt, style.image_style_suffix, variant, cfg.variant_hints)
        if len(prompt) > cfg.max_prompt_chars:
            problems.append(
                f"scene {scene.id}: prompt is {len(prompt)} characters; the limit is {cfg.max_prompt_chars}"
            )
        why = image_prompt_problem(prompt, settings.verify.allowed_capitalized)
        if why:
            problems.append(f"scene {scene.id}: {why}")
        hits = find_blocked(prompt, blocked_terms)
        if hits:
            problems.append(f"scene {scene.id}: blocked terms {hits}")
        name = f"img_{short_hash(scene.id, prompt, cfg.size, variant)}.png"
        plan.append(Planned(scene.id, prompt, variant, f"images/{name}"))
    if problems:
        raise ImagesError("image prompts rejected before any request: " + "; ".join(problems))
    return plan


def _usable(path: Path, min_side: int) -> bool:
    try:
        validate_image(path.read_bytes(), min_side)
    except (ImageRejected, OSError):
        return False
    return True


def _request(provider: ImageProvider, item: Planned, adir: Path, settings: Settings) -> None:
    """Ask `provider` for one picture, validate it, and store it atomically. Retries only junk replies."""
    cfg = settings.images
    last = "no attempt"
    for attempt in range(1 + cfg.invalid_retries):
        data = provider.generate(item.prompt, variant=item.variant)  # ImageError/QuotaExhausted propagate
        shape = getattr(provider, "last_response_shape", "")
        try:
            png = normalize_image(data, cfg.min_side)
        except ImageRejected as e:
            last = str(e)
            log.warning(
                "%s returned an unusable picture for scene %d (try %d): %s",
                provider.name,
                item.scene_id,
                attempt + 1,
                e,
            )
            continue
        target = adir / item.rel
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_bytes(png)
        os.replace(tmp, target)
        log.info(
            "scene %d: picture from %s%s",
            item.scene_id,
            provider.name,
            f" (reply shape: {shape})" if shape else "",
        )
        return
    raise ImageError(f"{provider.name} returned unusable pictures {1 + cfg.invalid_retries} times: {last}")


def _first_picture(
    candidates: Sequence[ImageProvider], item: Planned, adir: Path, settings: Settings
) -> ImageProvider:
    """The one moment a fallback is allowed: no picture exists yet, so no provider can be 'mixed' with."""
    failures: list[ImageError] = []
    for provider in candidates:
        try:
            _request(provider, item, adir, settings)
            return provider
        except ImageError as e:
            log.warning("%s failed for the first picture: %s", provider.name, e)
            failures.append(e)
    if len(failures) == 1:  # one candidate: keep its own error type and message
        raise failures[0]
    quota = [f for f in failures if isinstance(f, QuotaExhausted)]
    if len(failures) == len(quota):  # every provider is out of quota: keep the typed error (retry_after)
        raise max(quota, key=lambda q: q.retry_after)
    raise ImagesError("every image provider failed: " + " | ".join(str(f) for f in failures))


def images(
    job: Job,
    *,
    store: JobStore,
    settings: Settings,
    style: Style,
    providers: Sequence[ImageProvider],
    skipped: Sequence[str] = (),
    blocked_terms: list[str] | None = None,
) -> Job:
    if status_rank(job.status) >= status_rank(Status.RENDERED):
        return job  # idempotent
    if job.status is not Status.VERIFIED or job.script is None:
        raise RuntimeError(f"images needs a verified job, got {job.status.value!r}")

    plan = plan_images(
        job, settings, style, blocked_terms if blocked_terms is not None else blocked_terms_for(settings)
    )
    adir = store.asset_dir(job.job_id)
    (adir / "images").mkdir(exist_ok=True)
    pin_file = adir / "images" / "PROVIDER"
    pinned = read_pin(pin_file)
    min_side = settings.images.min_side

    missing = [p for p in plan if not _usable(adir / p.rel, min_side)]
    chosen_name = pinned or ""
    if missing:
        if pinned:
            candidates = [p for p in providers if p.name == pinned]
            if not candidates:
                raise ImagesError(
                    f"this job's pictures came from {pinned!r}, which is not available now "
                    f"({'; '.join(skipped) or 'not configured'}). Providers are never mixed within a video: "
                    "fix that provider, or delete images/PROVIDER and the job's pictures to start over."
                )
            chosen: ImageProvider | None = candidates[0]
        else:
            candidates = list(providers)
            if not candidates:
                raise ImagesError(
                    "no image provider is available: " + ("; ".join(skipped) or "none configured")
                )
            chosen = None
        for item in missing:
            if chosen is None:
                chosen = _first_picture(candidates, item, adir, settings)
                write_pin(pin_file, chosen.name)
            else:
                _request(chosen, item, adir, settings)
        assert chosen is not None
        chosen_name = chosen.name

    provider_label = chosen_name or "cached"
    updates = {
        p.scene_id: {
            "image_file": p.rel,
            "image_sha256": media.sha256_file(adir / p.rel),
            "image_provider": provider_label,
            "image_variant": p.variant,
        }
        for p in plan
    }
    provenance = {**job.provenance.model_dump(), "image_provider": provider_label}
    assets = {**job.assets.model_dump(), "scenes": merge_scene_assets(job, updates)}
    return evolve(job, assets=assets, provenance=provenance)
