"""Loads config/settings.yaml. Fails loudly if the file is missing or malformed."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "settings.yaml"
PROMPTS_DIR = DEFAULT_PATH.parent / "prompts"


class _Cfg(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LLMSettings(_Cfg):
    # Fallback chain, tried in order: "gemini" and "groq" are supported.
    providers: list[str] = Field(default_factory=lambda: ["gemini"], min_length=1)
    timeout_sec: float = Field(default=30.0, gt=0)
    # Retries after an *invalid answer* (bad JSON / failed validation), per provider.
    max_retries: int = Field(default=2, ge=0, le=5)
    # Model names change; keep them in config, not code.
    models: dict[str, str] = Field(default_factory=lambda: {"gemini": "gemini-2.5-flash"})
    # A Groq 429 whose text contains one of these (case-insensitive) is the DAILY limit: no backoff, the
    # chain moves on. UNVERIFIED wording (Groq's docs do not show it): adjust after seeing a real reply.
    groq_quota_markers: list[str] = Field(
        default_factory=lambda: ["per day", "tokens per day", "requests per day", "(tpd)", "(rpd)"]
    )


class VerifySettings(_Cfg):
    # Independent semantic passes; ANY pass finding a problem fails the job.
    llm_passes: int = Field(default=2, ge=1, le=3)
    # A "supported" verdict must quote the fact; shorter quotes prove nothing.
    min_quote_chars: int = Field(default=10, ge=1)
    # Relative to the config directory. Missing or empty file = error (fail closed).
    blocked_terms_file: str = "blocked_terms.txt"
    # Capitalized words allowed in image prompts (nationalities, months, ...).
    allowed_capitalized: list[str] = Field(default_factory=list)
    # The semantic checks must be made by a model other than the one that wrote the script. True = the
    # verify stage uses only providers whose name differs from provenance.llm_provider and FAILS if none
    # is left. False = allowed to reuse the writer, and the report says so (checks.verifier_independent).
    require_independent_verifier: bool = True


class FactCheckSettings(_Cfg):
    # Share of a fact's content words (stopwords removed, stemmed) that must appear in its evidence.
    min_text_evidence_overlap: float = Field(default=0.5, ge=0.0, le=1.0)
    # Relative to the config directory. Missing or empty lists = error (fail closed).
    wordlists_file: str = "wordlists.yaml"


class VideoSettings(_Cfg):
    """Geometry and limits of the finished video. Pixel values are at the canvas size below."""

    width: int = Field(default=1080, ge=100)
    height: int = Field(default=1920, ge=100)
    fps: int = Field(default=30, ge=10, le=60)

    # Real total length (spoken hook + scenes + tails) must land in this range.
    # Verify Instagram's current Reel length limits in Meta's docs; these are deliberately tighter.
    min_sec: float = Field(default=8.0, gt=0)
    max_sec: float = Field(default=45.0, gt=0)

    # Instagram's UI covers the top and bottom, so nothing important goes there.
    safe_top: int = Field(default=250, ge=0)
    safe_bottom: int = Field(default=380, ge=0)
    safe_side: int = Field(default=64, ge=0)
    # Accent ring around the picture. It is part of the framed block, so it sits INSIDE the safe
    # zones and the picture window is inset by it.
    window_border: int = Field(default=6, ge=0)

    tail_sec: float = Field(default=0.35, ge=0)  # silence after every spoken segment
    zoom_max: float = Field(default=1.08, ge=1.0)  # Ken Burns: at most this much zoom
    zoom_upscale: int = Field(default=4, ge=1, le=8)  # upscale BEFORE zoompan so it can't jitter
    zoom_alternate: bool = True  # zoom in on odd scenes, out on even ones

    crf: int = Field(default=20, ge=0, le=51)
    preset: str = "medium"
    audio_bitrate: str = "128k"
    audio_rate: int = 48000
    normalize_audio: bool = True
    ffmpeg_timeout_sec: float = Field(default=900.0, gt=0)

    caption_font_size: int = Field(default=64, ge=10)
    title_font_size: int = Field(default=44, ge=10)
    hook_font_size: int = Field(default=84, ge=10)
    caption_max_words: int = Field(default=6, ge=1)
    caption_max_lines: int = Field(default=2, ge=1)  # lines per spoken-caption chunk

    @property
    def frame_size(self) -> int:
        """Side of the square picture window: the width inside the side margins and the ring."""
        return self.width - 2 * self.frame_x

    @property
    def frame_x(self) -> int:
        return self.safe_side + self.window_border

    @property
    def frame_y(self) -> int:
        return self.safe_top + self.window_border

    @property
    def caption_zone(self) -> tuple[int, int]:
        """(top, bottom) of the area under the picture where captions live, above the bottom safe zone."""
        return self.frame_y + self.frame_size + 36, self.height - self.safe_bottom

    @model_validator(mode="after")
    def _geometry_fits(self) -> VideoSettings:
        if self.min_sec >= self.max_sec:
            raise ValueError("video.min_sec must be less than video.max_sec")
        if self.frame_size < 200:
            raise ValueError("safe_side leaves no room for the picture")
        top, bottom = self.caption_zone
        if bottom - top < 220:
            raise ValueError(
                f"caption zone is only {bottom - top}px tall (need >= 220): "
                "reduce safe_top/safe_bottom/safe_side"
            )
        # the title line plus the spoken-caption lines must fit in the zone (line pitch 1.25 x font size)
        needed = 1.25 * self.title_font_size + 16 + self.caption_max_lines * 1.25 * self.caption_font_size
        if needed > bottom - top:
            raise ValueError(
                f"title + {self.caption_max_lines} caption lines need {needed:.0f}px but the caption zone is "
                f"{bottom - top}px tall: reduce caption_max_lines or the font sizes"
            )
        return self


class CloudflareImageSettings(_Cfg):
    enabled: bool = True
    # UNVERIFIED against Cloudflare's current model list: confirm the id before relying on it.
    model: str = "@cf/black-forest-labs/flux-1-schnell"
    steps: int = Field(default=4, ge=1, le=8)
    # A 4xx/429 reply whose text contains any of these (case-insensitive) is the DAILY free quota,
    # not a rate limit: no backoff, fail with "retry after 00:00 UTC". UNVERIFIED wording: confirm
    # against a real exhausted-quota reply and adjust here (no code change needed).
    quota_markers: list[str] = Field(
        default_factory=lambda: ["daily free allocation", "free allocation", "neurons", "4006"]
    )


class PollinationsImageSettings(_Cfg):
    # OFF by default: anonymous use is throttled (about one request per 15 s) and its terms are unreviewed.
    enabled: bool = False
    base_url: str = "https://image.pollinations.ai/prompt"
    min_interval_sec: float = Field(default=15.0, ge=0)


class ImageSettings(_Cfg):
    # Tried in order, but ONE provider makes every picture of a video (never mixed within a video).
    providers: list[str] = Field(default_factory=lambda: ["cloudflare", "pollinations"], min_length=1)
    size: int = Field(default=1024, ge=512, le=2048)  # square side requested where the provider allows
    min_side: int = Field(default=512, ge=64)  # smaller pictures are rejected
    timeout_sec: float = Field(default=90.0, gt=0)
    # Cloudflare's documented prompt limit (UNVERIFIED): scene prompt + style suffix + variant hint must fit.
    max_prompt_chars: int = Field(default=2048, ge=200)
    # A provider that returns junk (not an image, blank) is asked again this many times, then the stage fails.
    invalid_retries: int = Field(default=2, ge=0, le=5)
    # `regen-scene` appends one of these (cycling) so a regenerated scene gets a genuinely different
    # prompt, because the Cloudflare request takes only `prompt` and `steps` (no seed).
    variant_hints: list[str] = Field(
        default_factory=lambda: [
            "from a different angle",
            "in a closer view",
            "with a different composition",
            "from further away",
            "at a different time of day",
        ],
        min_length=1,
    )
    cloudflare: CloudflareImageSettings = Field(default_factory=CloudflareImageSettings)
    pollinations: PollinationsImageSettings = Field(default_factory=PollinationsImageSettings)

    @model_validator(mode="after")
    def _hints_are_plain_lowercase(self) -> ImageSettings:
        for h in self.variant_hints:
            if not h.strip() or h != h.lower():
                raise ValueError(f"variant_hints must be non-empty and all lowercase, got {h!r}")
        return self


class PiperSettings(_Cfg):
    enabled: bool = True
    # Path to the voice's .onnx file (its .onnx.json sits next to it), relative to the project root.
    # Empty = no voice installed yet: the voice stage fails with instructions. Nothing is downloaded.
    model_file: str = ""
    voice: str = ""  # recorded in provenance, e.g. "en_US-ljspeech-medium"
    # Recorded in provenance. REQUIRED: copy it from the voice's model card; no license, no voice.
    license: str = ""
    timeout_sec: float = Field(default=120.0, gt=0)


class EdgeTTSSettings(_Cfg):
    # OFF by default and never installed or run in CI: unofficial service, terms not reviewed.
    enabled: bool = False
    voice: str = "en-US-AriaNeural"  # UNVERIFIED voice name
    license: str = "Microsoft online speech service (unofficial client); terms not reviewed"
    rate: str = "+0%"


class TTSSettings(_Cfg):
    # Tried in order; ONE voice narrates a whole video. "cloudflare_melotts" is a reserved, unbuilt slot.
    providers: list[str] = Field(default_factory=lambda: ["piper", "edge"], min_length=1)
    piper: PiperSettings = Field(default_factory=PiperSettings)
    edge: EdgeTTSSettings = Field(default_factory=EdgeTTSSettings)
    # Sanity limits on every clip; a clip outside them is rejected, not shipped.
    min_clip_sec: float = Field(default=0.3, gt=0)
    max_clip_sec: float = Field(default=40.0, gt=0)
    min_words_per_sec: float = Field(default=0.8, gt=0)  # fewer: mostly silence or a truncated clip
    max_words_per_sec: float = Field(default=6.0, gt=0)  # more: garbled or cut-off speech
    min_peak_db: float = Field(default=-30.0, le=0)  # quieter peak than this = silent clip


class OrchestratorSettings(_Cfg):
    """`orchestrate` does a bounded amount of work per run and NEVER publishes."""

    topics_file: str = "topics.yaml"  # relative to the config directory
    # New jobs are started only while fewer than this many rendered videos wait for your approval.
    max_pending_review: int = Field(default=3, ge=1)
    # per run (one job), retries and verify passes included. A hard stop; worst_case_llm_calls() says whether
    # a job that is rewritten the maximum number of times can finish inside it.
    max_llm_calls: int = Field(default=90, ge=1)
    # Times verify may reject a script and write_script is run again with the reviewer's notes. 0 = never
    # rewrite (the job goes to a human at its first verification failure).
    max_rewrites: int = Field(default=2, ge=0, le=5)
    max_run_sec: float = Field(default=1500.0, gt=0)  # checked between stages
    # A lock file older than this is presumed left by a crashed run and is replaced.
    lock_stale_sec: float = Field(default=7200.0, gt=0)


class Settings(_Cfg):
    # min_length: an empty list would reject every topic; better to fail at load.
    allowed_source_domains: list[str] = Field(min_length=1)

    # --- research ---
    min_source_chars: int = Field(default=3000, ge=1)  # shorter articles make thin videos
    max_prompt_chars: int = Field(default=30000, ge=1000)  # article text sent to the LLM
    min_facts: int = Field(default=5, ge=1)
    max_facts: int = Field(default=12, ge=1)
    min_evidence_chars: int = Field(default=20, ge=1)  # one-word "evidence" proves nothing

    # A stage that has run this many times may not be resumed (stops retry loops).
    max_attempts: int = Field(default=3, ge=1)

    # --- script ---
    target_duration_sec: float = Field(default=20.0, gt=0)

    @model_validator(mode="after")
    def _target_within_limits(self) -> Settings:
        if not self.video.min_sec <= self.target_duration_sec <= self.video.max_sec:
            raise ValueError(
                f"target_duration_sec ({self.target_duration_sec:g}) must be within "
                f"video.min_sec..video.max_sec ({self.video.min_sec:g}..{self.video.max_sec:g})"
            )
        return self

    llm: LLMSettings = Field(default_factory=LLMSettings)
    images: ImageSettings = Field(default_factory=ImageSettings)
    tts: TTSSettings = Field(default_factory=TTSSettings)
    verify: VerifySettings = Field(default_factory=VerifySettings)
    fact_check: FactCheckSettings = Field(default_factory=FactCheckSettings)
    video: VideoSettings = Field(default_factory=VideoSettings)
    orchestrator: OrchestratorSettings = Field(default_factory=OrchestratorSettings)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # REELFACTORY_CONFIG lets tests/CI point at another file.
    path = Path(os.environ.get("REELFACTORY_CONFIG", DEFAULT_PATH))
    return Settings.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
