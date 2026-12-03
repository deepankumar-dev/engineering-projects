"""Synthetic pictures and narration, so the render pipeline can be exercised with no network and no quota.

Gradient pictures stand in for generated art; sine-wave tones stand in for speech. The finished
video from these is a layout/timing/encoding check, not a content check.
"""

from __future__ import annotations

import hashlib
import math
import struct
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from reelfactory.models import Job, Post, Script, content_digest
from reelfactory.store import JobStore

SAMPLE_ID = "2026-10-14-901"
SAMPLE_HOOK = "What if a crack made something more valuable?"
SAMPLE_SCENES = [
    (
        "Mended with gold",
        "Kintsugi mends broken pottery with lacquer and powdered gold, "
        "so the cracks become part of the design.",
    ),
    (
        "Cracks on show",
        "Instead of hiding the repair, the golden seams are left visible, "
        "which turns damage into decoration.",
    ),
    (
        "A way of seeing",
        "It is closely tied to Japanese aesthetics and the idea of wabi-sabi in ceramics.",
    ),
]
SAMPLE_PALETTE = [
    ((231, 111, 81), (42, 157, 143)),
    ((69, 123, 157), (241, 250, 238)),
    ((233, 196, 106), (38, 70, 83)),
]


def gradient_image(
    side: int, top: tuple[int, int, int], bottom: tuple[int, int, int], label: str = ""
) -> Image.Image:
    """A vertical gradient with a diagonal stripe pattern (so zoom and crop are visible) and a label."""
    mask = Image.linear_gradient("L").resize((side, side), Image.Resampling.BILINEAR)
    img = Image.composite(Image.new("RGB", (side, side), bottom), Image.new("RGB", (side, side), top), mask)
    draw = ImageDraw.Draw(img)
    step = max(side // 16, 8)
    for k in range(-side, side * 2, step * 2):
        draw.line([(k, 0), (k + side, side)], fill=(255, 255, 255), width=max(side // 200, 2))
    if label:
        font = ImageFont.load_default(size=max(side // 10, 12))
        draw.text(
            (side // 2, side // 2),
            label,
            fill=(255, 255, 255),
            font=font,
            anchor="mm",
            stroke_width=4,
            stroke_fill=(0, 0, 0),
        )
    return img


def write_sine_wav(
    path: Path, seconds: float, freq: float = 220.0, rate: int = 48000, amp: float = 0.25
) -> None:
    """A mono 16-bit WAV with a gentle on/off pulse (so a human can hear where speech 'would be')."""
    n = round(seconds * rate)
    frames = bytearray()
    for i in range(n):
        t = i / rate
        envelope = 0.55 + 0.45 * math.sin(2 * math.pi * 2.5 * t)
        fade = min(1.0, t / 0.02, (seconds - t) / 0.02)  # 20ms fades avoid clicks
        frames += struct.pack(
            "<h", int(32767 * amp * envelope * max(fade, 0.0) * math.sin(2 * math.pi * freq * t))
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def build_sample_job(
    store: JobStore,
    hook_sec: float = 2.6,
    scene_secs: tuple[float, ...] = (5.2, 5.8, 5.4),
    side: int = 1024,
) -> Job:
    """A VERIFIED job with complete synthetic images and audio on disk, ready for `assemble`."""
    source_rel, source_sha = store.save_source(SAMPLE_ID, "Synthetic source text for the sample job.")
    facts = [
        {
            "id": f"f{i}",
            "text": f"Synthetic fact {i}.",
            "evidence": f"Synthetic evidence number {i} for the sample.",
        }
        for i in range(1, len(SAMPLE_SCENES) + 1)
    ]
    scenes = [
        {
            "id": i,
            "voiceover": voice,
            "caption": caption,
            "image_prompt": "a cracked ceramic bowl with golden seams, flat illustration",
            "fact_ids": [f"f{i}"],
            "duration_sec": 6.5 if i < 3 else 7.0,
        }
        for i, (caption, voice) in enumerate(SAMPLE_SCENES, start=1)
    ]
    script = {"language": "en", "target_duration_sec": 20, "hook": SAMPLE_HOOK, "scenes": scenes}
    post = {
        "caption": "The story behind kintsugi.",
        "hashtags": ["#kintsugi"],
        "ai_label": True,
        "source_credit": "Synthetic sample. Images are AI-generated.",
    }
    digest = content_digest(Script.model_validate(script), Post.model_validate(post))

    adir = store.asset_dir(SAMPLE_ID)
    write_sine_wav(adir / "audio" / "hook.wav", hook_sec, freq=330.0)
    scene_assets = []
    for i, secs in enumerate(scene_secs, start=1):
        top, bottom = SAMPLE_PALETTE[(i - 1) % len(SAMPLE_PALETTE)]
        image = gradient_image(side, top, bottom, label=f"Scene {i}")
        image_rel = f"images/img_{hashlib.sha256(f'sample-{i}'.encode()).hexdigest()[:16]}.png"
        (adir / "images").mkdir(exist_ok=True)
        image.save(adir / image_rel)
        write_sine_wav(adir / "audio" / f"scene_{i}.wav", secs, freq=220.0 + 40 * i)
        scene_assets.append(
            {
                "scene_id": i,
                "image_file": image_rel,
                "image_sha256": hashlib.sha256((adir / image_rel).read_bytes()).hexdigest(),
                "image_provider": "synthetic",
                "audio_file": f"audio/scene_{i}.wav",
                "audio_duration_sec": secs,
            }
        )

    job = Job.model_validate(
        {
            "job_id": SAMPLE_ID,
            "status": "verified",
            "topic": {
                "title": "Kintsugi",
                "source_url": "https://en.wikipedia.org/wiki/Kintsugi",
                "retrieved_at": "2026-10-14T06:00:00+00:00",
                "source_text_file": source_rel,
                "source_sha256": source_sha,
            },
            "facts": facts,
            "script": script,
            "post": post,
            "checks": {"claims_verified": True, "content_sha256": digest},
            "assets": {
                "scenes": scene_assets,
                "hook_audio_file": "audio/hook.wav",
                "hook_audio_duration_sec": hook_sec,
            },
            "provenance": {
                "llm_provider": "synthetic",
                "image_provider": "synthetic",
                "tts_provider": "synthetic",
            },
        }
    )
    store.save(job)
    return job
