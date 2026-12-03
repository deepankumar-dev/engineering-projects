"""assemble: pictures + narration + captions -> one validated 1080x1920 MP4.

Timeline: the audio is the clock. It plays back to back as  hook, scene 1, scene 2 ...  starting
at t=0, each segment followed by a short silent tail. The first picture is on screen from t=0, so
it stays up while the hook is spoken. Real (measured) audio lengths drive everything; the
planned scene durations in the script are only a plan.

Layout: a branded 1080x1920 frame (gradient + accent ring) with a rounded square window. The
moving picture shows through the window; spoken-caption text sits under it, inside the safe zones.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from reelfactory import media
from reelfactory.captions import SceneText, build_ass, build_cues
from reelfactory.imaging import contact_sheet, region_stddev, render_frame
from reelfactory.models import Job, Review, Status, status_rank
from reelfactory.settings import Settings, VideoSettings
from reelfactory.stages.runner import evolve
from reelfactory.store import JobStore
from reelfactory.style import Style

MIN_WINDOW_STDDEV = 3.0  # a picture window flatter than this is blank/broken
AUDIO_LENGTH_TOLERANCE = 0.05  # recorded vs actual audio length, seconds
SAMPLE_POINTS = (0.15, 0.5, 0.85)  # where in the video to take preview frames


class RenderError(Exception):
    """The video could not be built, or the result failed validation."""


@dataclass(frozen=True)
class Timeline:
    hook_sec: float
    scene_secs: tuple[float, ...]
    tail: float

    @property
    def scene_starts(self) -> tuple[float, ...]:
        starts, t = [], self.hook_sec + self.tail
        for d in self.scene_secs:
            starts.append(t)
            t += d + self.tail
        return tuple(starts)

    @property
    def video_secs(self) -> tuple[float, ...]:
        """How long each picture is on screen. Picture 1 also covers the spoken hook."""
        segs = [d + self.tail for d in self.scene_secs]
        segs[0] += self.hook_sec + self.tail
        return tuple(segs)

    @property
    def total(self) -> float:
        return self.hook_sec + self.tail + sum(d + self.tail for d in self.scene_secs)


def compute_timeline(hook_sec: float, scene_secs: list[float], tail: float) -> Timeline:
    if not scene_secs:
        raise ValueError("a video needs at least one scene")
    return Timeline(hook_sec, tuple(scene_secs), tail)


# ---------------- the ffmpeg command ----------------


def _zoom_expr(index: int, frames: int, video: VideoSettings) -> str:
    """Linear zoom by output frame number `on` (alternating in/out per scene, if configured)."""
    span = video.zoom_max - 1.0
    zoom_in = (index % 2 == 0) or not video.zoom_alternate
    if zoom_in:
        return f"1+{span:.6f}*on/{frames}"
    return f"{video.zoom_max:.6f}-{span:.6f}*on/{frames}"


def zoom_filter(index: int, frames: int, video: VideoSettings) -> str:
    """crop to square -> upscale -> zoompan: the moving picture for one scene (input label not included).

    Upscaling BEFORE zoompan matters: zoompan positions its crop window on whole input pixels, so
    the rounding error is at most half an input pixel, which is `zoom / zoom_upscale / 2` output
    pixels. At zoom_upscale=4 that is ~0.14px (invisible); at 1 it is ~0.54px (visible shimmer).
    """
    fs, up = video.frame_size, video.frame_size * video.zoom_upscale
    return (
        f"crop=w='min(iw,ih)':h='min(iw,ih)',scale={up}:{up}:flags=lanczos,"
        f"zoompan=z='{_zoom_expr(index, frames, video)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s={fs}x{fs}:fps={video.fps},setsar=1"
    )


def build_filter_graph(tl: Timeline, video: VideoSettings) -> str:
    """Input order: pictures 0..S-1, hook audio S, scene audio S+1..2S, frame overlay 2S+1."""
    s = len(tl.scene_secs)
    frame_idx = 2 * s + 1
    parts: list[str] = []

    for i, secs in enumerate(tl.video_secs):
        n = max(2, round(secs * video.fps))
        parts.append(f"[{i}:v]{zoom_filter(i, n, video)}[v{i}]")
    parts.append("".join(f"[v{i}]" for i in range(s)) + f"concat=n={s}:v=1:a=0[vc]")
    parts.append(f"[vc]pad={video.width}:{video.height}:{video.frame_x}:{video.frame_y}:color=black[pd]")
    parts.append(f"[pd][{frame_idx}:v]overlay=0:0:format=auto:shortest=1[vo]")
    parts.append("[vo]ass=captions.ass:fontsdir=fonts[vout]")

    audio_inputs = list(range(s, 2 * s + 1))  # hook, then scenes
    for k, idx in enumerate(audio_inputs):
        parts.append(f"[{idx}:a]aresample={video.audio_rate},apad=pad_dur={tl.tail:.3f}[a{k}]")
    parts.append(
        "".join(f"[a{k}]" for k in range(len(audio_inputs))) + f"concat=n={len(audio_inputs)}:v=0:a=1[ac]"
    )
    if video.normalize_audio:
        parts.append(f"[ac]loudnorm=I=-16:TP=-1.5:LRA=11,aresample={video.audio_rate}[aout]")
    else:
        parts.append("[ac]anull[aout]")
    return ";".join(parts)


def build_command(
    ffmpeg: str,
    tl: Timeline,
    video: VideoSettings,
    image_files: list[str],
    hook_audio: str,
    scene_audio: list[str],
    out_file: str,
) -> list[str]:
    """Full ffmpeg argument list. All paths are relative: the process runs inside the job's asset dir."""
    cmd = [ffmpeg, "-y", "-nostdin", "-hide_banner", "-v", "error"]
    for img in image_files:
        cmd += ["-i", img]
    for audio in [hook_audio, *scene_audio]:
        cmd += ["-i", audio]
    cmd += ["-loop", "1", "-framerate", str(video.fps), "-t", f"{tl.total:.3f}", "-i", "frame.png"]
    cmd += ["-filter_complex", build_filter_graph(tl, video)]
    cmd += ["-map", "[vout]", "-map", "[aout]"]
    cmd += ["-c:v", "libx264", "-preset", video.preset, "-crf", str(video.crf), "-pix_fmt", "yuv420p"]
    cmd += ["-r", str(video.fps), "-c:a", "aac", "-b:a", video.audio_bitrate, "-ar", str(video.audio_rate)]
    cmd += ["-movflags", "+faststart", "-t", f"{tl.total:.3f}", out_file]
    return cmd


# ---------------- the stage ----------------


def _missing_inputs(job: Job) -> list[str]:
    assert job.script is not None
    by_id = {s.scene_id: s for s in job.assets.scenes}
    missing = []
    for scene in job.script.scenes:
        sa = by_id.get(scene.id)
        if sa is None or not sa.image_file:
            missing.append(f"scene {scene.id} image")
        if sa is None or not sa.audio_file or sa.audio_duration_sec <= 0:
            missing.append(f"scene {scene.id} audio")
    if not job.assets.hook_audio_file or job.assets.hook_audio_duration_sec <= 0:
        missing.append("hook audio")
    return missing


def assemble(
    job: Job,
    *,
    store: JobStore,
    settings: Settings,
    style: Style,
    ffmpeg: str | None = None,
    ffprobe: str | None = None,
) -> Job:
    if status_rank(job.status) >= status_rank(Status.RENDERED):
        return job  # idempotent
    if job.status is not Status.VERIFIED or job.script is None or job.post is None:
        raise RuntimeError(f"assemble needs a verified job, got {job.status.value!r}")
    missing = _missing_inputs(job)
    if missing:
        raise RenderError(f"assemble needs images and voice first; missing: {', '.join(missing)}")

    video = settings.video
    ffmpeg = ffmpeg or media.locate("ffmpeg")
    ffprobe = ffprobe or media.locate("ffprobe")
    adir = store.asset_dir(job.job_id)

    scene_assets = {s.scene_id: s for s in job.assets.scenes}
    ordered = [scene_assets[s.id] for s in job.script.scenes]
    images = [sa.image_file for sa in ordered]
    audio = [sa.audio_file for sa in ordered]
    for rel in [*images, *audio, job.assets.hook_audio_file]:
        if not (adir / rel).is_file():
            raise RenderError(f"input file is missing: {rel}")
    for sa in ordered:
        if sa.image_sha256 and media.sha256_file(adir / sa.image_file) != sa.image_sha256:
            raise RenderError(f"{sa.image_file} changed since it was generated (hash mismatch)")
    # The recorded length is what the timeline and captions use, so prove it matches the real file.
    for rel, recorded in [(a.audio_file, a.audio_duration_sec) for a in ordered] + [
        (job.assets.hook_audio_file, job.assets.hook_audio_duration_sec)
    ]:
        actual = media.audio_duration(adir / rel, ffprobe)
        if abs(actual - recorded) > AUDIO_LENGTH_TOLERANCE:
            raise RenderError(f"{rel} is {actual:.2f}s but the job recorded {recorded:.2f}s")

    tl = compute_timeline(
        job.assets.hook_audio_duration_sec, [a.audio_duration_sec for a in ordered], video.tail_sec
    )
    if not video.min_sec <= tl.total <= video.max_sec:
        raise RenderError(
            f"the video would be {tl.total:.1f}s; allowed {video.min_sec:g}..{video.max_sec:g}s "
            "(rewrite the script shorter or longer, then verify again)"
        )

    # supporting files, all inside the job's asset dir so the ffmpeg command can use relative paths
    render_frame(video, style.brand).save(adir / "frame.png")
    (adir / "fonts").mkdir(exist_ok=True)
    shutil.copyfile(style.brand.font_path, adir / "fonts" / style.brand.font_path.name)
    cues = build_cues(
        job.script.hook,
        tl.hook_sec,
        [
            SceneText(s.caption, s.voiceover, a.audio_duration_sec)
            for s, a in zip(job.script.scenes, ordered, strict=True)
        ],
        video.tail_sec,
        video,
        style.brand.font_path,
    )
    (adir / "captions.ass").write_text(build_ass(cues, video, style.brand), encoding="utf-8")

    tmp, final = adir / "video.tmp.mp4", adir / "video.mp4"
    tmp.unlink(missing_ok=True)
    cmd = build_command(ffmpeg, tl, video, images, job.assets.hook_audio_file, audio, tmp.name)
    try:
        media.run(cmd, timeout=video.ffmpeg_timeout_sec, cwd=adir)
    except media.MediaError as e:
        tmp.unlink(missing_ok=True)
        raise RenderError(f"ffmpeg failed: {e}") from e
    os.replace(tmp, final)

    spec = media.VideoSpec(video.width, video.height, video.fps, video.min_sec, video.max_sec, tl.total)
    problems = media.validate_video(final, spec, ffprobe)
    frames = _sample_frames(final, tl.total, adir, ffmpeg)
    window = (
        video.frame_x,
        video.frame_y,
        video.frame_x + video.frame_size,
        video.frame_y + video.frame_size,
    )
    for at, img in zip(SAMPLE_POINTS, frames, strict=True):
        if region_stddev(img, window) < MIN_WINDOW_STDDEV:
            problems.append(f"the picture window is blank at {at:.0%} of the video")
    if problems:
        final.unlink(missing_ok=True)  # never leave an invalid file that looks like a finished one
        raise RenderError("rendered video failed validation: " + "; ".join(problems))

    contact_sheet(frames).save(adir / "preview.jpg", quality=85)
    assets = job.assets.model_dump()
    assets.update(
        captions_file="captions.ass",
        preview_file="preview.jpg",
        video="video.mp4",
        video_sha256=media.sha256_file(final),
        video_probe=media.probe_video(final, ffprobe).model_dump(),
    )
    # a new render always starts un-approved
    return evolve(job, status=Status.RENDERED, assets=assets, review=Review().model_dump())


def _sample_frames(video_file: Path, total: float, adir: Path, ffmpeg: str) -> list[Image.Image]:
    frames = []
    for point in SAMPLE_POINTS:
        out = adir / f"_frame_{int(point * 100)}.png"
        media.extract_frame(video_file, total * point, out, ffmpeg)
        with Image.open(out) as im:
            frames.append(im.convert("RGB"))
        out.unlink(missing_ok=True)
    return frames
