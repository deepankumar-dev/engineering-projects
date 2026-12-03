"""Policy for tests that need a real ffmpeg: skip locally if it is missing, but FAIL when CI=true.

A silently skipped render test in CI would let a broken pipeline look green, so CI must never skip.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping

import pytest

from reelfactory import media


def require_ffmpeg(
    locate: Callable[[str], str] = media.locate, env: Mapping[str, str] | None = None
) -> tuple[str, str]:
    """Return (ffmpeg, ffprobe) paths, or skip (local) / fail (CI)."""
    env = os.environ if env is None else env
    try:
        return locate("ffmpeg"), locate("ffprobe")
    except media.MediaError as e:
        if env.get("CI", "").lower() == "true":
            pytest.fail(f"CI=true but ffmpeg/ffprobe is not available: {e}", pytrace=False)
        pytest.skip(f"ffmpeg not available: {e}")
