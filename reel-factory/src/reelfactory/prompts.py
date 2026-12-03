"""Prompt templates live in config/prompts/*.txt, never as strings in code."""

from __future__ import annotations

from pathlib import Path
from string import Template

from reelfactory.settings import PROMPTS_DIR


def render(name: str, prompts_dir: Path = PROMPTS_DIR, **values: object) -> str:
    # string.Template ($var) instead of str.format: prompts contain JSON braces.
    # substitute() (not safe_substitute) so a missing variable is an error.
    text = (prompts_dir / f"{name}.txt").read_text(encoding="utf-8")
    return Template(text).substitute({k: str(v) for k, v in values.items()})
