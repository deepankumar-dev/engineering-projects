"""How a scene's image prompt becomes the text sent to the image provider (and how long it may be).

Final prompt = scene prompt + ", " + style suffix [+ ", " + variant hint].  The scene prompt is
capped so that the whole thing fits the provider's limit even with the longest hint.
"""

from __future__ import annotations

from collections.abc import Sequence

SEPARATOR = ", "


def variant_hint(variant: int, hints: Sequence[str]) -> str:
    """Variant 0 is the original picture (no hint); variant n uses hint n, cycling."""
    if variant <= 0 or not hints:
        return ""
    return hints[(variant - 1) % len(hints)]


def compose_prompt(scene_prompt: str, suffix: str, variant: int, hints: Sequence[str]) -> str:
    parts = [scene_prompt.strip().rstrip(".,; "), suffix.strip()]
    hint = variant_hint(variant, hints)
    if hint:
        parts.append(hint)
    return SEPARATOR.join(p for p in parts if p)


def max_scene_prompt_chars(limit: int, suffix: str, hints: Sequence[str]) -> int:
    """Longest scene image_prompt that still fits `limit` after the suffix and the longest hint are added."""
    longest = max((len(h) for h in hints), default=0)
    overhead = len(SEPARATOR) + len(suffix.strip()) + (len(SEPARATOR) + longest if longest else 0)
    return limit - overhead
