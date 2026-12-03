import copy

import pytest

from reelfactory.models import Post, Script, Status, content_digest, status_rank


def _sample() -> dict:
    """A fully published job, hand-written. Tests copy and break it."""
    return {
        "schema_version": "1.0",
        "job_id": "2026-10-14-001",
        "status": "published",
        "topic": {
            "title": "Kintsugi",
            "source_type": "wikipedia",
            "source_url": "https://en.wikipedia.org/wiki/Kintsugi",
            "retrieved_at": "2026-10-14T06:00:00+00:00",
            "source_text_file": "2026-10-14-001.source.txt",
            "source_sha256": "a" * 64,
        },
        "facts": [
            {
                "id": "f1",
                "text": "Kintsugi repairs broken pottery with lacquer mixed with powdered gold.",
                "evidence": "repairing pottery with lacquer dusted or mixed with powdered gold",
            },
            {
                "id": "f2",
                "text": "The technique is associated with Japanese aesthetics.",
                "evidence": "Japanese aesthetics",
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
            "source_credit": "Source: Wikipedia, Kintsugi",
        },
        "checks": {"claims_verified": True, "unsupported_claims": [], "blocked_terms_found": []},
        "assets": {
            "scenes": [
                {
                    "scene_id": 1,
                    "image_file": "images/img_a.png",
                    "image_sha256": "a" * 64,
                    "image_provider": "cloudflare",
                    "audio_file": "audio/s1.wav",
                    "audio_duration_sec": 5.0,
                },
                {
                    "scene_id": 2,
                    "image_file": "images/img_b.png",
                    "image_sha256": "b" * 64,
                    "image_provider": "cloudflare",
                    "audio_file": "audio/s2.wav",
                    "audio_duration_sec": 5.5,
                },
            ],
            "hook_audio_file": "audio/hook.wav",
            "hook_audio_duration_sec": 2.5,
            "captions_file": "captions.ass",
            "preview_file": "preview.jpg",
            "video": "video.mp4",
            "video_sha256": "c" * 64,
            "video_probe": {
                "width": 1080,
                "height": 1920,
                "fps": 30,
                "duration_sec": 14.6,
                "video_codec": "h264",
                "pix_fmt": "yuv420p",
                "audio_codec": "aac",
                "size_bytes": 1234567,
            },
        },
        "provenance": {"llm_provider": "gemini", "image_provider": "cloudflare", "tts_provider": "edge"},
        "publish": {"media_id": "17900000000000000", "published_at": "2026-10-14T12:00:00+00:00"},
        "errors": [],
    }


@pytest.fixture
def sample() -> dict:
    d = copy.deepcopy(_sample())
    # verify binds its result to the exact script + post it checked
    d["checks"]["content_sha256"] = content_digest(
        Script.model_validate(d["script"]), Post.model_validate(d["post"])
    )
    return d


@pytest.fixture
def job_at(sample):
    """Build a *consistent* job dict at a status: keeps only what that status allows."""

    def make(status: str, failed_at: str | None = None) -> dict:
        d = copy.deepcopy(sample)
        rank = status_rank(Status(failed_at or status))
        d["status"], d["failed_at_stage"] = status, failed_at
        if rank < 1:
            d["facts"] = []
            d["topic"].update(source_text_file="", source_sha256="", retrieved_at=None)
        if rank < 2:
            d["script"] = None
            d["post"] = None
        if rank < 3:
            d["checks"] = {}
        if rank < 4:
            d["assets"] = {}
            d["review"] = {}
        if status != "published":
            d["publish"] = {}
        return d

    return make


# ---------------- real-ffmpeg fixtures (shared, rendered once per test session) ----------------

import shutil as _shutil  # noqa: E402

from ffmpeg_helpers import require_ffmpeg  # noqa: E402

RENDER_HOOK_SEC = 1.2
RENDER_SCENE_SECS = (1.6, 1.8, 1.6)


@pytest.fixture(scope="session")
def ffmpeg_tools() -> tuple[str, str]:
    """(ffmpeg, ffprobe). Skips locally when missing; FAILS when CI=true."""
    return require_ffmpeg()


@pytest.fixture(scope="session")
def video_settings():
    """Real defaults, except the minimum length is lowered so tests can use short clips."""
    from reelfactory.settings import get_settings

    return get_settings().video.model_copy(update={"min_sec": 3.0})


@pytest.fixture(scope="session")
def render_settings(video_settings):
    from reelfactory.settings import get_settings

    return get_settings().model_copy(update={"video": video_settings})


@pytest.fixture(scope="session")
def rendered_env(tmp_path_factory, ffmpeg_tools, render_settings):
    """(store_dir, rendered Job). Treat as read-only; copy with `copy_env` before changing anything."""
    from reelfactory.stages.assemble import assemble
    from reelfactory.store import JobStore
    from reelfactory.style import load_style
    from reelfactory.synthetic import build_sample_job

    root = tmp_path_factory.mktemp("rendered")
    store = JobStore(root)
    job = build_sample_job(store, RENDER_HOOK_SEC, RENDER_SCENE_SECS, side=640)
    done = assemble(
        job,
        store=store,
        settings=render_settings,
        style=load_style(),
        ffmpeg=ffmpeg_tools[0],
        ffprobe=ffmpeg_tools[1],
    )
    return root, done


@pytest.fixture
def copy_env(rendered_env, tmp_path):
    """A private, writable copy of the rendered store, and its job."""
    src, job = rendered_env
    dst = tmp_path / "store"
    _shutil.copytree(src, dst)
    return dst, job
