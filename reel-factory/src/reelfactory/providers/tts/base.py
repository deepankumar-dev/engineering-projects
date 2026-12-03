"""Text-to-speech provider interface.

A provider writes ONE audio file for ONE piece of text. It does not measure, normalize or cache: the voice
stage ffprobes every clip (the audio is the video's clock) and reuses files by deterministic name.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class TTSError(Exception):
    """The provider could not produce usable speech (not installed, no voice, crashed, empty output)."""


class TTSProvider(Protocol):
    name: str  # e.g. "piper"; recorded in provenance
    voice: str  # the exact voice/model, e.g. "en_US-ljspeech-medium"; recorded in provenance
    license: str  # the voice's license string; recorded in provenance
    suffix: str  # file extension this provider writes, e.g. ".wav"

    def synthesize(self, text: str, out_path: Path) -> None: ...
