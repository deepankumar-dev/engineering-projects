"""edge-tts adapter. OPTIONAL: off by default, not installed in CI, never run in CI.

edge-tts is an unofficial client for a Microsoft online speech service. Its terms are not reviewed here and
the service may block cloud addresses; that is why Piper is the default.

Per the project owner: pass boundary="WordBoundary". Reading edge-tts 7.2.8's source shows `Communicate`
takes a `boundary` argument that DEFAULTS to "SentenceBoundary", so it is passed explicitly. (This project
does not use the word timings; clip lengths are measured with ffprobe.)
"""

from __future__ import annotations

import asyncio
import importlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from reelfactory.providers.tts.base import TTSError

CommunicateFactory = Callable[..., Any]


def _load_factory() -> CommunicateFactory:
    try:
        module = importlib.import_module("edge_tts")
    except ImportError as e:
        raise TTSError("edge-tts is not installed (pip install -e '.[edge]')") from e
    factory: CommunicateFactory = module.Communicate
    return factory


class EdgeTTSProvider:
    name = "edge-tts"
    suffix = ".mp3"

    def __init__(
        self,
        *,
        voice: str,
        license: str,
        rate: str = "+0%",
        communicate_factory: CommunicateFactory | None = None,
    ) -> None:
        if not license.strip():
            raise TTSError("tts.edge.license is empty")
        self.voice, self.license, self._rate = voice, license, rate
        self._factory = communicate_factory

    def synthesize(self, text: str, out_path: Path) -> None:
        factory = self._factory or _load_factory()
        try:
            communicate = factory(text, self.voice, rate=self._rate, boundary="WordBoundary")
            asyncio.run(communicate.save(str(out_path)))
        except TTSError:
            raise
        except Exception as e:  # network, service refusal, bad voice name...: all just "this provider failed"
            raise TTSError(f"edge-tts failed: {type(e).__name__}") from e
        if not out_path.is_file() or out_path.stat().st_size == 0:
            raise TTSError("edge-tts finished but wrote no audio")
