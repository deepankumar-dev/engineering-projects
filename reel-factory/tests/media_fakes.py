"""Fakes for the images / voice stages: no network, no model downloads, no real speech engine."""

from __future__ import annotations

import io
import shutil
from collections.abc import Callable
from pathlib import Path

from PIL import Image

from reelfactory.models import Job
from reelfactory.providers.tts.base import TTSError
from reelfactory.stages.runner import evolve
from reelfactory.stages.voice import Measure
from reelfactory.store import JobStore
from reelfactory.synthetic import SAMPLE_ID, build_sample_job, gradient_image


def png_bytes(seed: int = 0, side: int = 640) -> bytes:
    """A decodable, non-blank picture (different seeds give different pictures)."""
    img = gradient_image(side, (40 + seed * 7 % 200, 90, 160), (220, 120 + seed * 5 % 100, 60))
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def jpeg_bytes(seed: int = 0, side: int = 640) -> bytes:
    out = io.BytesIO()
    Image.open(io.BytesIO(png_bytes(seed, side))).save(out, format="JPEG")
    return out.getvalue()


class FakeImage:
    """Image provider that answers from a script (bytes, or an Exception to raise), then from `default`."""

    def __init__(self, name: str = "fake-img", script: list[bytes | Exception] | None = None) -> None:
        self.name = name
        self._script = list(script or [])
        self.calls: list[tuple[str, int]] = []  # (prompt, variant)

    def generate(self, prompt: str, *, variant: int) -> bytes:
        self.calls.append((prompt, variant))
        if self._script:
            item = self._script.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return png_bytes(len(self.calls))


class FakeTTS:
    """TTS provider that writes the TEXT into the file; the fake Measure below reads it back."""

    suffix = ".wav"

    def __init__(
        self,
        name: str = "fake-tts",
        voice: str = "fake-voice",
        license: str = "test license",
        fail_on: Callable[[str], bool] | None = None,
    ) -> None:
        self.name, self.voice, self.license = name, voice, license
        self._fail_on = fail_on
        self.calls: list[str] = []

    def synthesize(self, text: str, out_path: Path) -> None:
        self.calls.append(text)
        if self._fail_on and self._fail_on(text):
            raise TTSError("fake engine failure")
        out_path.write_bytes(text.encode("utf-8"))


def fake_measure(words_per_sec: float = 2.5, peak_db: float = -6.0) -> Measure:
    """Duration = words / words_per_sec, read from the text the FakeTTS stored in the file."""

    def duration(path: Path) -> float:
        return len(path.read_bytes().decode("utf-8").split()) / words_per_sec

    return Measure(duration=duration, peak_db=lambda path: peak_db)


def verified_job(store: JobStore) -> Job:
    """A VERIFIED job that has a script but no pictures or audio yet (what images/voice start from)."""
    job = build_sample_job(store, 1.0, (1.0, 1.0, 1.0), side=640)
    adir = store.asset_dir(SAMPLE_ID)
    for leftover in ("images", "audio"):  # the sample's synthetic files are not what these stages produce
        shutil.rmtree(adir / leftover, ignore_errors=True)
    job = evolve(job, assets={}, provenance={"llm_provider": "synthetic"})
    store.save(job)
    assert store.load(SAMPLE_ID).assets.scenes == []
    return job
