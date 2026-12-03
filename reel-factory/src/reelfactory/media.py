"""ffmpeg / ffprobe wrappers and the objective definition of a finished video.

Every subprocess call uses an argument list (never a shell), has a timeout, and turns a
failure into a MediaError that carries the tail of ffmpeg's own error output.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from reelfactory.models import VideoProbe


class MediaError(Exception):
    """ffmpeg/ffprobe is missing, failed, or produced something unusable."""


def locate(name: str) -> str:
    """Find `ffmpeg` / `ffprobe`: $FFMPEG_BIN / $FFPROBE_BIN, then PATH, then winget's install folder.

    The winget fallback exists because a shell opened before the install does not see the new PATH.
    """
    env = os.environ.get(f"{name.upper()}_BIN")
    if env:
        if not Path(env).exists():
            raise MediaError(f"{name.upper()}_BIN points to {env!r}, which does not exist")
        return env
    found = shutil.which(name)
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA")
    if local:
        pattern = os.path.join(
            local, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", "bin", f"{name}.exe"
        )
        hits = sorted(glob.glob(pattern, recursive=True))
        if hits:
            return hits[-1]
    raise MediaError(
        f"{name} not found. Install FFmpeg (Windows: winget install Gyan.FFmpeg; Linux: apt install ffmpeg) "
        f"or set {name.upper()}_BIN to its full path."
    )


def run(
    cmd: Sequence[str | Path], *, timeout: float, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a command (no shell). Raises MediaError with the last lines of stderr on any failure."""
    argv = [str(c) for c in cmd]
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            check=False,
            stdin=subprocess.DEVNULL,  # ffmpeg otherwise waits on stdin when one is attached
        )
    except subprocess.TimeoutExpired as e:
        raise MediaError(f"{Path(argv[0]).name} timed out after {timeout:g}s") from e
    except OSError as e:
        raise MediaError(f"could not run {argv[0]}: {e}") from e
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-25:])
        raise MediaError(f"{Path(argv[0]).name} failed (exit {proc.returncode}):\n{tail}")
    return proc


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------------- probing ----------------


def probe_json(path: Path, ffprobe: str | None = None) -> dict:  # type: ignore[type-arg]
    proc = run(
        [
            ffprobe or locate("ffprobe"),
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            path,
        ],
        timeout=60,
    )
    try:
        data = json.loads(proc.stdout)
    except ValueError as e:
        raise MediaError(f"ffprobe returned unreadable output for {path.name}") from e
    return data  # type: ignore[no-any-return]


def audio_duration(path: Path, ffprobe: str | None = None) -> float:
    data = probe_json(path, ffprobe)
    try:
        return float(data["format"]["duration"])
    except (KeyError, ValueError, TypeError) as e:
        raise MediaError(f"{path.name} has no readable duration") from e


def audio_peak_db(path: Path, ffmpeg: str | None = None) -> float:
    """Loudest moment of an audio file in dB (0 = full scale). A silent clip is about -91 or "-inf"."""
    proc = run(
        [
            ffmpeg or locate("ffmpeg"),
            "-hide_banner",
            "-nostats",
            "-nostdin",
            "-v",
            "info",
            "-i",
            path,
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        timeout=120,
    )
    m = re.search(r"max_volume:\s*(-?inf|-?[0-9.]+)\s*dB", proc.stderr)
    if m is None:
        raise MediaError(f"could not measure the volume of {path.name}")
    return -120.0 if "inf" in m.group(1) else float(m.group(1))


def integrated_loudness_lufs(path: Path, ffmpeg: str | None = None) -> float:
    """EBU R128 integrated loudness of the file's audio, in LUFS (what `loudnorm` aims at)."""
    proc = run(
        [
            ffmpeg or locate("ffmpeg"),
            "-hide_banner",
            "-nostats",
            "-nostdin",
            "-v",
            "info",
            "-i",
            path,
            "-vn",
            "-af",
            "ebur128=framelog=quiet",
            "-f",
            "null",
            "-",
        ],
        timeout=300,
    )
    hits = re.findall(r"I:\s*(-?[0-9.]+)\s*LUFS", proc.stderr)
    if not hits:
        raise MediaError(f"could not measure the loudness of {path.name}")
    return float(hits[-1])  # the summary block at the end of the run


def _fps(rate: str) -> float:
    num, _, den = rate.partition("/")
    try:
        return float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe_video(path: Path, ffprobe: str | None = None) -> VideoProbe:
    data = probe_json(path, ffprobe)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise MediaError(f"{path.name} has no video stream")
    if audio is None:
        raise MediaError(f"{path.name} has no audio stream")
    try:
        return VideoProbe(
            width=int(video["width"]),
            height=int(video["height"]),
            fps=_fps(video.get("avg_frame_rate", "0/1")),
            duration_sec=float(data["format"]["duration"]),
            video_codec=str(video.get("codec_name", "")),
            pix_fmt=str(video.get("pix_fmt", "")),
            audio_codec=str(audio.get("codec_name", "")),
            size_bytes=int(data["format"]["size"]),
        )
    except (KeyError, ValueError, TypeError) as e:
        raise MediaError(f"{path.name}: incomplete ffprobe data ({e})") from e


# ---------------- the objective definition of "done" ----------------


@dataclass(frozen=True)
class VideoSpec:
    width: int
    height: int
    fps: int
    min_sec: float
    max_sec: float
    expected_sec: float  # sum of the real audio segments
    duration_tol: float = 0.5  # container length vs expected
    fps_tol: float = 0.1


def faststart_ok(path: Path) -> bool:
    """True if the `moov` box comes before `mdat` (the file can start playing while downloading)."""
    moov = mdat = None
    with path.open("rb") as f:
        offset = 0
        while True:
            head = f.read(8)
            if len(head) < 8:
                break
            size, kind = int.from_bytes(head[:4], "big"), head[4:8]
            header_len = 8
            if size == 1:  # 64-bit size follows
                size = int.from_bytes(f.read(8), "big")
                header_len = 16
            if kind == b"moov" and moov is None:
                moov = offset
            elif kind == b"mdat" and mdat is None:
                mdat = offset
            if moov is not None and mdat is not None:
                break
            if size == 0:  # box extends to EOF
                break
            if size < header_len:
                break
            offset += size
            f.seek(offset)
    return moov is not None and mdat is not None and moov < mdat


def validate_video(path: Path, spec: VideoSpec, ffprobe: str | None = None) -> list[str]:
    """Everything that must be true of a finished video. Returns problems (empty list = valid)."""
    try:
        p = probe_video(path, ffprobe)
    except MediaError as e:
        return [str(e)]
    problems: list[str] = []
    if (p.width, p.height) != (spec.width, spec.height):
        problems.append(f"size is {p.width}x{p.height}, expected {spec.width}x{spec.height}")
    if p.video_codec != "h264":
        problems.append(f"video codec is {p.video_codec!r}, expected 'h264'")
    if p.pix_fmt != "yuv420p":
        problems.append(f"pixel format is {p.pix_fmt!r}, expected 'yuv420p'")
    if abs(p.fps - spec.fps) > spec.fps_tol:
        problems.append(f"frame rate is {p.fps:.2f}, expected {spec.fps}")
    if p.audio_codec != "aac":
        problems.append(f"audio codec is {p.audio_codec!r}, expected 'aac'")
    if not spec.min_sec <= p.duration_sec <= spec.max_sec:
        problems.append(f"duration {p.duration_sec:.2f}s is outside {spec.min_sec:g}..{spec.max_sec:g}s")
    if abs(p.duration_sec - spec.expected_sec) > spec.duration_tol:
        problems.append(
            f"duration {p.duration_sec:.2f}s differs from the audio timeline ({spec.expected_sec:.2f}s) "
            f"by more than {spec.duration_tol:g}s"
        )
    if not faststart_ok(path):
        problems.append("moov atom is not at the start of the file (missing +faststart)")
    return problems


def extract_frame(video: Path, at_sec: float, out_png: Path, ffmpeg: str | None = None) -> None:
    run(
        [
            ffmpeg or locate("ffmpeg"),
            "-y",
            "-v",
            "error",
            "-ss",
            f"{at_sec:.3f}",
            "-i",
            video,
            "-frames:v",
            "1",
            out_png,
        ],
        timeout=120,
    )
    if not out_png.exists():
        raise MediaError(f"no frame could be extracted at {at_sec:.2f}s")
