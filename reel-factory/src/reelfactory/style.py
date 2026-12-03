"""Loads config/style.yaml (the look of the finished video)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from reelfactory.settings import DEFAULT_PATH

PROJECT_ROOT = DEFAULT_PATH.parent.parent
STYLE_PATH = DEFAULT_PATH.parent / "style.yaml"
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class BrandStyle(BaseModel):
    model_config = ConfigDict(extra="forbid")

    background_top: str
    background_bottom: str
    accent: str
    text: str
    outline: str
    window_radius: int = Field(default=40, ge=0)
    font_file: str

    @field_validator("background_top", "background_bottom", "accent", "text", "outline")
    @classmethod
    def _hex_color(cls, v: str) -> str:
        if not _HEX.match(v):
            raise ValueError(f"colors must look like #rrggbb, got {v!r}")
        return v

    @property
    def font_path(self) -> Path:
        return PROJECT_ROOT / self.font_file


class Style(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand: BrandStyle
    # Appended to every scene's image prompt. All lowercase, because verify treats any capital letter in
    # an image prompt as a name; blocked terms are re-checked on the final prompt by the images stage.
    image_style_suffix: str = Field(min_length=3, max_length=400)

    @field_validator("image_style_suffix")
    @classmethod
    def _plain_lowercase(cls, v: str) -> str:
        v = v.strip()
        if v != v.lower():
            raise ValueError("image_style_suffix must be all lowercase (capital letters read as names)")
        return v


@lru_cache(maxsize=1)
def load_style() -> Style:
    style = Style.model_validate(yaml.safe_load(STYLE_PATH.read_text(encoding="utf-8")))
    if not style.brand.font_path.exists():
        raise FileNotFoundError(f"caption font not found: {style.brand.font_path}")
    return style


def rgb(hex_color: str) -> tuple[int, int, int]:
    return int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16)
