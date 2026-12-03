"""Real ffmpeg: loudness normalization is measured, and voice -> images -> assemble works end to end.

Skipped locally when ffmpeg is missing; FAILS when CI=true (see ffmpeg_helpers).
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

import pytest

from media_fakes import FakeImage, verified_job
from reelfactory import media
from reelfactory.blocklist import blocked_terms_for
from reelfactory.models import Status, is_approved, rerender
from reelfactory.settings import get_settings
from reelfactory.stages.assemble import assemble
from reelfactory.stages.images import images
from reelfactory.stages.runner import run_stage
from reelfactory.stages.voice import default_measure, voice
from reelfactory.store import JobStore
from reelfactory.style import load_style
from reelfactory.synthetic import SAMPLE_ID, build_sample_job, write_sine_wav

S = get_settings()
TARGET_LUFS = -16.0  # what assemble's loudnorm aims at


class ToneTTS:
    """Writes a real sine-wave WAV as long as 'speech' at 5.5 words/s would be."""

    name, voice, license, suffix = "tone", "tone-voice", "test", ".wav"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def synthesize(self, text: str, out_path: Path) -> None:
        self.calls.append(text)
        write_sine_wav(out_path, len(text.split()) / 5.5)


def test_measured_loudness_lands_near_the_loudnorm_target_and_is_better_than_unnormalized(
    rendered_env, ffmpeg_tools, render_settings, tmp_path
):
    ffmpeg, ffprobe = ffmpeg_tools
    root, done = rendered_env
    normalized = media.integrated_loudness_lufs(
        JobStore(root).asset_path(done.job_id, done.assets.video), ffmpeg
    )

    store = JobStore(tmp_path)
    job = build_sample_job(store, 1.2, (1.6, 1.6, 1.6), side=640)
    raw_settings = render_settings.model_copy(
        update={"video": render_settings.video.model_copy(update={"normalize_audio": False})}
    )
    raw = assemble(
        job, store=store, settings=raw_settings, style=load_style(), ffmpeg=ffmpeg, ffprobe=ffprobe
    )
    unnormalized = media.integrated_loudness_lufs(store.asset_path(raw.job_id, raw.assets.video), ffmpeg)

    print(f"\nloudness: normalized {normalized:.1f} LUFS, unnormalized {unnormalized:.1f} LUFS")
    assert abs(normalized - TARGET_LUFS) <= 2.0
    assert abs(normalized - TARGET_LUFS) < abs(unnormalized - TARGET_LUFS) - 1.0  # normalizing really helps


def test_peak_and_loudness_helpers_measure_real_audio(tmp_path, ffmpeg_tools):
    ffmpeg, _ = ffmpeg_tools
    loud, quiet = tmp_path / "loud.wav", tmp_path / "quiet.wav"
    write_sine_wav(loud, 2.0, amp=0.5)
    write_sine_wav(quiet, 2.0, amp=0.05)
    assert media.audio_peak_db(loud, ffmpeg) > media.audio_peak_db(quiet, ffmpeg) + 15
    assert media.integrated_loudness_lufs(loud, ffmpeg) > media.integrated_loudness_lufs(quiet, ffmpeg) + 15


def test_voice_images_assemble_end_to_end_and_regen_scene_remakes_only_one_picture(
    tmp_path, ffmpeg_tools, render_settings
):
    ffmpeg, ffprobe = ffmpeg_tools
    store = JobStore(tmp_path)
    verified_job(store)
    tts, pics = ToneTTS(), FakeImage("fake-img")
    measure = default_measure(ffmpeg, ffprobe)
    style = load_style()

    def run_all() -> None:
        run_stage(
            store, SAMPLE_ID, "voice",
            partial(voice, store=store, settings=render_settings, providers=[tts], measure=measure),
        )  # fmt: skip
        run_stage(
            store, SAMPLE_ID, "images",
            partial(
                images, store=store, settings=render_settings, style=style, providers=[pics],
                blocked_terms=blocked_terms_for(render_settings),
            ),
        )  # fmt: skip
        render = partial(
            assemble, store=store, settings=render_settings, style=style, ffmpeg=ffmpeg, ffprobe=ffprobe
        )
        run_stage(store, SAMPLE_ID, "assemble", render)

    run_all()
    job = store.load(SAMPLE_ID)
    assert job.status is Status.RENDERED and job.assets.video_probe is not None
    assert (job.provenance.tts_provider, job.provenance.tts_voice) == ("tone", "tone-voice")
    assert job.provenance.tts_voice_license == "test" and job.provenance.image_provider == "fake-img"
    assert len(tts.calls) == 4 and len(pics.calls) == 3
    # the recorded clip lengths are the REAL ones (assemble re-checks them against the files)
    for sa in job.assets.scenes:
        assert sa.audio_duration_sec == pytest.approx(
            media.audio_duration(store.asset_path(SAMPLE_ID, sa.audio_file), ffprobe), abs=0.05
        )

    # approve, then regenerate scene 2: approval is voided, voice is reused, one picture is requested
    store.save(job.model_copy(update={"review": _approval(job)}))
    assert is_approved(store.load(SAMPLE_ID))
    store.save(rerender(store.load(SAMPLE_ID), scene=2))
    run_all()
    again = store.load(SAMPLE_ID)
    assert again.status is Status.RENDERED and not is_approved(again)
    assert len(tts.calls) == 4  # no new narration
    assert len(pics.calls) == 4  # exactly one new picture (scene 2)
    assert pics.calls[-1][1] == 1  # at variant 1
    assert again.assets.video_sha256 != job.assets.video_sha256


def _approval(job):
    from datetime import UTC, datetime

    from reelfactory.models import Review

    return Review(
        approved_video_sha256=job.assets.video_sha256,
        approved_content_sha256=job.checks.content_sha256,
        approved_at=datetime.now(UTC),
    )
