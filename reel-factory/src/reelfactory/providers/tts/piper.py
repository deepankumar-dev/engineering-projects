"""Piper adapter: runs the `piper` command line that ships with the pinned `piper-tts` package.

Used through its command line (not its Python API) because that interface is small and stable: reading
the pinned version's source (v1.8.0) shows `-m/--model`, `--output_file`, and text read from stdin when no
text is given. If you change the pin, re-check those flags.

LICENSES (not legal advice; check them yourself):
- `piper-tts` is GPL-3.0-or-later according to its PyPI metadata. This project only RUNS it as a separate
  program and does not ship it, but if you ever distribute this project together with it, read the GPL.
- Each VOICE has its own license (see its MODEL_CARD). That string is required in config and is written
  into every video's provenance.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from reelfactory.providers.tts.base import TTSError

Runner = Callable[..., "subprocess.CompletedProcess[str]"]


class PiperProvider:
    name = "piper"
    suffix = ".wav"

    def __init__(
        self,
        *,
        model_file: Path,
        voice: str,
        license: str,
        timeout_sec: float,
        run: Runner = subprocess.run,
        python: str = sys.executable,
    ) -> None:
        if not license.strip():
            raise TTSError(
                "tts.piper.license is empty: copy the voice's license from its model card "
                "(no license, no voice)"
            )
        if not voice.strip():
            raise TTSError("tts.piper.voice is empty: name the voice (it is recorded in provenance)")
        if not model_file.is_file():
            raise TTSError(
                f"Piper voice file not found: {model_file}. Nothing is downloaded automatically; "
                "see tts.piper in config/settings.yaml"
            )
        config = Path(str(model_file) + ".json")
        if not config.is_file():
            raise TTSError(f"Piper voice config not found next to the model: {config}")
        self._model, self.voice, self.license = model_file, voice, license
        self._timeout, self._run, self._python = timeout_sec, run, python

    def synthesize(self, text: str, out_path: Path) -> None:
        line = " ".join(text.split())  # Piper treats each stdin line as one utterance
        if not line:
            raise TTSError("nothing to say: the text is empty")
        cmd = [self._python, "-m", "piper", "--model", str(self._model), "--output_file", str(out_path)]
        kwargs: dict[str, Any] = {
            "input": line + "\n",
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "timeout": self._timeout,
        }
        try:
            proc = self._run(cmd, **kwargs)
        except subprocess.TimeoutExpired as e:
            raise TTSError(f"piper timed out after {self._timeout:g}s") from e
        except OSError as e:
            raise TTSError(f"could not start piper: {type(e).__name__}") from e
        if proc.returncode != 0:
            tail = (proc.stderr or "").strip()[-300:]
            if "No module named piper" in tail:
                raise TTSError("piper-tts is not installed (pip install -e '.[tts]')")
            raise TTSError(f"piper failed (exit {proc.returncode}): {tail}")
        if not out_path.is_file() or out_path.stat().st_size == 0:
            raise TTSError("piper finished but wrote no audio")
