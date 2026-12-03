"""voice: narration audio for the hook and every scene, from ONE voice.

The audio is the clock of the finished video, so everything here is measured, not trusted:
- every clip is ffprobed for its real length and checked for silence and for an impossible speaking rate
  (a truncated or garbled clip fails the stage instead of becoming a video);
- the whole narration must fit the video length limits BEFORE any picture is requested, because this stage
  runs first and costs no quota (a script that is too long never spends image quota);
- the voice's name and license string are recorded in provenance, and a voice without a license is refused.

One voice per video: the first clip decides (the provider list is a fallback ORDER for that first clip) and
is pinned in `audio/PROVIDER`; a later failure fails the stage (resumable) rather than switching voice.
Clips are named `aud_<sha16>.<ext>` from (text, provider, voice), so reruns reuse them.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from reelfactory import media
from reelfactory.models import Job, Status, status_rank
from reelfactory.providers.tts.base import TTSError, TTSProvider
from reelfactory.settings import Settings, TTSSettings
from reelfactory.stages.assemble import compute_timeline
from reelfactory.stages.mediautil import merge_scene_assets, read_pin, short_hash, write_pin
from reelfactory.stages.runner import evolve
from reelfactory.store import JobStore

log = logging.getLogger("reelfactory.voice")


class VoiceError(Exception):
    """The narration could not be produced, or it would not make an allowed video."""


class ClipRejected(TTSError):
    """A clip was produced but is unusable (silent, wrong length, impossible speaking rate)."""


@dataclass(frozen=True)
class Measure:
    """How clips are measured. Real ffprobe/ffmpeg by default; tests inject fakes for the pure logic."""

    duration: Callable[[Path], float]
    peak_db: Callable[[Path], float]


def default_measure(ffmpeg: str | None = None, ffprobe: str | None = None) -> Measure:
    return Measure(
        duration=lambda p: media.audio_duration(p, ffprobe or media.locate("ffprobe")),
        peak_db=lambda p: media.audio_peak_db(p, ffmpeg or media.locate("ffmpeg")),
    )


def check_clip(path: Path, text: str, cfg: TTSSettings, measure: Measure) -> float:
    """Return the clip's measured length, or raise ClipRejected saying why it is unusable."""
    try:
        seconds = measure.duration(path)
        peak = measure.peak_db(path)
    except media.MediaError as e:
        raise ClipRejected(f"cannot read the audio: {e}") from e
    if not cfg.min_clip_sec <= seconds <= cfg.max_clip_sec:
        raise ClipRejected(f"clip is {seconds:.2f}s; allowed {cfg.min_clip_sec:g}..{cfg.max_clip_sec:g}s")
    rate = len(text.split()) / seconds
    if not cfg.min_words_per_sec <= rate <= cfg.max_words_per_sec:
        raise ClipRejected(
            f"{rate:.1f} words/s is not plausible speech "
            f"({cfg.min_words_per_sec:g}..{cfg.max_words_per_sec:g}); "
            "the clip is probably truncated, padded or garbled"
        )
    if peak < cfg.min_peak_db:
        raise ClipRejected(f"clip is silent (loudest moment {peak:.0f} dB, threshold {cfg.min_peak_db:g} dB)")
    return seconds


def _voice_key(provider: TTSProvider) -> str:
    return f"{provider.name}|{provider.voice}"


def _clip_rel(text: str, provider: TTSProvider) -> str:
    return f"audio/aud_{short_hash(text, _voice_key(provider))}{provider.suffix}"


def _synthesize(
    provider: TTSProvider, text: str, rel: str, adir: Path, cfg: TTSSettings, measure: Measure
) -> float:
    """Write one clip next to its final name, validate it, then move it into place."""
    target = adir / rel
    partial = target.with_name(target.stem + ".partial" + target.suffix)
    partial.unlink(missing_ok=True)
    try:
        provider.synthesize(text, partial)
        seconds = check_clip(partial, text, cfg, measure)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    os.replace(partial, target)
    return seconds


def _clip(
    provider: TTSProvider, text: str, adir: Path, cfg: TTSSettings, measure: Measure
) -> tuple[str, float]:
    """The clip for `text`: reuse an earlier attempt's file if it still passes the checks, else make it."""
    rel = _clip_rel(text, provider)
    if (adir / rel).is_file():
        try:
            return rel, check_clip(adir / rel, text, cfg, measure)
        except ClipRejected:
            log.warning("discarding %s: it no longer passes the clip checks", rel)
    return rel, _synthesize(provider, text, rel, adir, cfg, measure)


def voice(
    job: Job,
    *,
    store: JobStore,
    settings: Settings,
    providers: Sequence[TTSProvider],
    skipped: Sequence[str] = (),
    measure: Measure | None = None,
) -> Job:
    if status_rank(job.status) >= status_rank(Status.RENDERED):
        return job  # idempotent
    if job.status is not Status.VERIFIED or job.script is None:
        raise RuntimeError(f"voice needs a verified job, got {job.status.value!r}")

    cfg = settings.tts
    measure = measure or default_measure()
    adir = store.asset_dir(job.job_id)
    (adir / "audio").mkdir(exist_ok=True)
    pin_file = adir / "audio" / "PROVIDER"
    pinned = read_pin(pin_file)

    # (key, text): "hook" first, then each scene's voiceover
    units: list[tuple[str, str]] = [("hook", job.script.hook)] + [
        (f"scene:{s.id}", s.voiceover) for s in job.script.scenes
    ]

    if pinned:
        candidates = [p for p in providers if _voice_key(p) == pinned]
        if not candidates:
            raise VoiceError(
                f"this job's narration used {pinned!r}, which is not available now "
                f"({'; '.join(skipped) or 'not configured'}). One voice narrates a whole video: fix that "
                "voice, or delete audio/PROVIDER and the job's audio files to start over."
            )
        chosen: TTSProvider | None = candidates[0]
    else:
        candidates = list(providers)
        if not candidates:
            raise VoiceError(
                "no narration provider is available: " + ("; ".join(skipped) or "none configured")
            )
        chosen = None

    seconds: dict[str, float] = {}
    files: dict[str, str] = {}
    for key, text in units:
        if chosen is not None:
            files[key], seconds[key] = _clip(chosen, text, adir, cfg, measure)
            continue
        failures: list[TTSError] = []
        for provider in candidates:
            try:
                rel, seconds[key] = _clip(provider, text, adir, cfg, measure)
            except TTSError as e:
                log.warning("%s failed for the first clip: %s", provider.name, e)
                failures.append(e)
                continue
            chosen, files[key] = provider, rel
            write_pin(pin_file, _voice_key(provider))
            break
        else:
            if len(failures) == 1:  # one candidate: keep its own error type and message
                raise failures[0]
            reasons = " | ".join(f"{p.name}: {f}" for p, f in zip(candidates, failures, strict=True))
            raise VoiceError("every narration provider failed: " + reasons)

    assert chosen is not None
    if not chosen.license.strip():
        raise VoiceError(f"voice {chosen.voice!r} has no license string; refusing to use it")

    hook_sec = seconds["hook"]
    scene_secs = [seconds[f"scene:{s.id}"] for s in job.script.scenes]
    tl = compute_timeline(hook_sec, scene_secs, settings.video.tail_sec)
    low, high = settings.video.min_sec, settings.video.max_sec
    if not low <= tl.total <= high:
        raise VoiceError(
            f"the narration would make a {tl.total:.1f}s video; allowed {low:g}..{high:g}s. "
            "Rewrite the script shorter or longer (nothing was spent on pictures)."
        )

    updates = {
        s.id: {"audio_file": files[f"scene:{s.id}"], "audio_duration_sec": seconds[f"scene:{s.id}"]}
        for s in job.script.scenes
    }
    assets = {
        **job.assets.model_dump(),
        "scenes": merge_scene_assets(job, updates),
        "hook_audio_file": files["hook"],
        "hook_audio_duration_sec": hook_sec,
    }
    provenance = {
        **job.provenance.model_dump(),
        "tts_provider": chosen.name,
        "tts_voice": chosen.voice,
        "tts_voice_license": chosen.license,
    }
    return evolve(job, assets=assets, provenance=provenance)
