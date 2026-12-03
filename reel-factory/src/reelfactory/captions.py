"""Caption timing, layout and the .ass file.

Text is wrapped with real font metrics (Pillow) and written with explicit line breaks, so what the
tests measure is what libass draws. Pillow's size N is the em size; libass's Fontsize is the line
height, which makes its glyphs a bit smaller, so every width measured here is conservative.

Timing source (v1): each scene's spoken text is split into short chunks and the scene's MEASURED
audio duration is shared between them in proportion to character count. For 4-6 second scenes
the error is small, and it works the same for every TTS provider.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import ImageFont
from PIL.ImageFont import FreeTypeFont

from reelfactory.settings import VideoSettings
from reelfactory.style import BrandStyle

LINE_HEIGHT = 1.25  # line pitch as a multiple of the font size
EDGE_PAD = 16  # keep text this far inside the picture-window width


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str
    kind: str  # "hook" | "title" | "sub"


@dataclass(frozen=True)
class SceneText:
    caption: str  # short on-screen title
    voiceover: str  # spoken (and shown as subtitle chunks)
    duration: float  # measured audio length


@dataclass(frozen=True)
class Box:
    """Where one cue is drawn, in canvas pixels (axis-aligned bounding box of its text block)."""

    kind: str
    x0: float
    y0: float
    x1: float
    y1: float
    lines: tuple[str, ...]
    font_size: int


# ---------------- chunking and wrapping ----------------


# A caption chunk should not end on one of these ("repair, the" / "a"): the next chunk would open
# mid-phrase. Presentational only, so it lives here rather than in the fact-check word lists.
_DANGLING = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "to",
        "in",
        "on",
        "at",
        "by",
        "for",
        "with",
        "from",
        "and",
        "or",
        "but",
        "as",
        "if",
        "so",
        "than",
        "that",
        "which",
        "who",
        "is",
        "are",
        "was",
        "were",
        "be",
    }
)


def _balanced_split(words: list[str], max_words: int) -> list[list[str]]:
    parts = math.ceil(len(words) / max_words)
    size = math.ceil(len(words) / parts)
    groups = [words[i : i + size] for i in range(0, len(words), size)]
    # Move a trailing function word to the start of the next chunk; keep every chunk non-empty.
    for i in range(len(groups) - 1):
        while len(groups[i]) > 1 and groups[i][-1].lower().strip(".,;:!?\"'") in _DANGLING:
            groups[i + 1].insert(0, groups[i].pop())
    return [g for g in groups if g]


def chunk_words(text: str, max_words: int) -> list[str]:
    """Split into sentences, then into balanced chunks of about `max_words` words (no 1-word orphans,
    no chunk ending on a dangling function word). A chunk can exceed max_words by a word or two
    when that avoids a dangling word; `fit_chunks` still guarantees it fits on screen."""
    chunks: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        words = sentence.split()
        if words:
            chunks += [" ".join(g) for g in _balanced_split(words, max_words)]
    return chunks


def load_font(path: Path, size: int) -> FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def wrap_lines(text: str, font: FreeTypeFont, max_width: float) -> list[str]:
    """Greedy word wrap by pixel width. A single word wider than max_width gets its own (too wide) line."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if current and font.getlength(trial) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def fits(text: str, font: FreeTypeFont, max_width: float, max_lines: int) -> bool:
    lines = wrap_lines(text, font, max_width)
    return len(lines) <= max_lines and all(font.getlength(line) <= max_width for line in lines)


def fit_chunks(text: str, font: FreeTypeFont, max_width: float, max_words: int, max_lines: int) -> list[str]:
    """Chunk `text` so every chunk fits in `max_lines` lines of `max_width`; split further if it doesn't."""

    def split(chunk: str) -> list[str]:
        words = chunk.split()
        if fits(chunk, font, max_width, max_lines) or len(words) == 1:
            return [chunk]
        mid = len(words) // 2
        return split(" ".join(words[:mid])) + split(" ".join(words[mid:]))

    return [piece for chunk in chunk_words(text, max_words) for piece in split(chunk)]


# ---------------- timing ----------------


def proportional_cues(chunks: Sequence[str], start: float, duration: float, kind: str = "sub") -> list[Cue]:
    """Share `duration` between chunks by length; the cues tile [start, start+duration] exactly."""
    if not chunks:
        return []
    weights = [max(len(c), 1) for c in chunks]
    total = sum(weights)
    cues, t = [], start
    for i, (chunk, w) in enumerate(zip(chunks, weights, strict=True)):
        end = start + duration if i == len(chunks) - 1 else t + duration * w / total
        cues.append(Cue(t, end, chunk, kind))
        t = end
    return cues


def build_cues(
    hook: str,
    hook_sec: float,
    scenes: Sequence[SceneText],
    tail: float,
    video: VideoSettings,
    font_path: Path,
) -> list[Cue]:
    """All cues on the final timeline (audio: hook, then each scene; every segment ends in `tail` silence)."""
    cues = [Cue(0.0, hook_sec + tail, hook, "hook")]
    t = hook_sec + tail
    font = load_font(font_path, video.caption_font_size)
    width = video.frame_size - 2 * EDGE_PAD
    for scene in scenes:
        cues.append(Cue(t, t + scene.duration + tail, scene.caption, "title"))
        chunks = fit_chunks(scene.voiceover, font, width, video.caption_max_words, video.caption_max_lines)
        cues += proportional_cues(chunks, t, scene.duration, "sub")
        t += scene.duration + tail
    return cues


# ---------------- layout ----------------


MIN_HOOK_SIZE = 40


def _hook_size(text: str, video: VideoSettings, font_path: Path) -> int:
    """Largest hook font size (starting at the configured one, shrinking 8% at a time) whose wrapped
    text fits the caption zone."""
    zone_top, zone_bottom = video.caption_zone
    max_w = video.frame_size - 2 * EDGE_PAD
    size = video.hook_font_size
    while size > MIN_HOOK_SIZE:
        font = load_font(font_path, size)
        lines = wrap_lines(text, font, max_w)
        if len(lines) * size * LINE_HEIGHT <= zone_bottom - zone_top and all(
            font.getlength(line) <= max_w for line in lines
        ):
            return size
        size = round(size * 0.92)
    return MIN_HOOK_SIZE


def layout_cues(cues: Sequence[Cue], video: VideoSettings, font_path: Path) -> list[Box]:
    """Place every cue inside the caption zone, wrapped to the picture-window width.

    Raises ValueError if text cannot fit (the caller should shorten or re-chunk it).
    """
    zone_top, zone_bottom = video.caption_zone
    max_w = video.frame_size - 2 * EDGE_PAD
    title_h = video.title_font_size * LINE_HEIGHT
    cx = video.width / 2
    boxes: list[Box] = []
    for cue in cues:
        size: int
        top: float
        bottom: float
        if cue.kind == "hook":
            size = _hook_size(cue.text, video, font_path)
            top, bottom = zone_top, zone_bottom
        elif cue.kind == "title":
            size, top, bottom = video.title_font_size, zone_top, zone_top + title_h + 8
        else:
            size = video.caption_font_size
            top, bottom = zone_top + title_h + 16, zone_bottom
        font = load_font(font_path, size)
        lines = wrap_lines(cue.text, font, max_w)
        block_h = len(lines) * size * LINE_HEIGHT
        block_w = max(font.getlength(line) for line in lines) if lines else 0.0
        centre_y = (top + bottom) / 2
        box = Box(
            cue.kind,
            cx - block_w / 2,
            centre_y - block_h / 2,
            cx + block_w / 2,
            centre_y + block_h / 2,
            tuple(lines),
            size,
        )
        if cue.kind == "title" and len(lines) > 1:
            raise ValueError(f"title must be a single line, got {len(lines)}: {cue.text!r}")
        if block_w > max_w or box.y0 < zone_top or box.y1 > zone_bottom:
            raise ValueError(f"{cue.kind} text does not fit the caption zone: {cue.text!r}")
        boxes.append(box)
    return boxes


# ---------------- the .ass file ----------------


def ass_time(t: float) -> str:
    cs = round(max(t, 0.0) * 100)
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _ass_color(hex_color: str) -> str:
    r, g, b = hex_color[1:3], hex_color[3:5], hex_color[5:7]
    return f"&H00{b}{g}{r}&".upper()  # ASS is &HAABBGGRR


def _ass_text(lines: Sequence[str]) -> str:
    clean = [line.replace("{", "(").replace("}", ")").replace("\\", "") for line in lines]
    return "\\N".join(clean)


def font_family(font_path: Path, size: int = 40) -> str:
    return str(load_font(font_path, size).getname()[0])


def build_ass(cues: Sequence[Cue], video: VideoSettings, brand: BrandStyle) -> str:
    boxes = layout_cues(cues, video, brand.font_path)
    family = font_family(brand.font_path)
    outline = _ass_color(brand.outline)

    def style(name: str, size: int, color: str, outline_px: int) -> str:
        # Bold=-1: the bundled font file IS the bold face. Alignment 5 = centred on the \pos point.
        return (
            f"Style: {name},{family},{size},{_ass_color(color)},&H000000FF&,{outline},&H00000000&,"
            f"-1,0,0,0,100,100,0,0,1,{outline_px},0,5,0,0,0,1"
        )

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {video.width}",
        f"PlayResY: {video.height}",
        "WrapStyle: 2",  # no automatic wrapping: only our explicit line breaks
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        style("Hook", video.hook_font_size, brand.accent, 6),
        style("Title", video.title_font_size, brand.accent, 4),
        style("Sub", video.caption_font_size, brand.text, 5),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for cue, box in zip(cues, boxes, strict=True):
        name = {"hook": "Hook", "title": "Title"}.get(cue.kind, "Sub")
        x, y = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
        override = f"{{\\an5\\pos({x:.0f},{y:.0f})\\fs{box.font_size}}}"
        times = f"{ass_time(cue.start)},{ass_time(cue.end)}"
        lines.append(f"Dialogue: 0,{times},{name},,0,0,0,,{override}{_ass_text(box.lines)}")
    return "\n".join(lines) + "\n"
