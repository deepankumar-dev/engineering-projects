"""Builds the configured narration providers (those enabled and usable)."""

from __future__ import annotations

from pathlib import Path

from reelfactory.providers.tts.base import TTSError, TTSProvider
from reelfactory.providers.tts.edge import EdgeTTSProvider
from reelfactory.providers.tts.piper import PiperProvider
from reelfactory.settings import Settings
from reelfactory.style import PROJECT_ROOT

# ----------------------------------------------------------------------------------------------------
# SLOT (not built, on purpose): Cloudflare Workers AI MeloTTS adapter.
#   A future `providers/tts/cloudflare_melotts.py` would implement the TTSProvider protocol and be added
#   to the branch below. It is a network provider on the same Cloudflare account as the pictures, so it
#   would need the same backoff/quota handling (providers/http.py) and its own license string. Nothing
#   about its API has been verified. Until it exists, listing "cloudflare_melotts" under tts.providers
#   is reported as skipped, never silently ignored.
# ----------------------------------------------------------------------------------------------------
RESERVED_SLOTS = ("cloudflare_melotts",)


def build_tts_providers(settings: Settings, root: Path = PROJECT_ROOT) -> tuple[list[TTSProvider], list[str]]:
    """Providers in config order, plus a reason for every listed provider that was left out."""
    cfg = settings.tts
    providers: list[TTSProvider] = []
    skipped: list[str] = []
    for name in cfg.providers:
        if name == "piper":
            if not cfg.piper.enabled:
                skipped.append("piper: disabled in config")
            elif not cfg.piper.model_file:
                skipped.append(
                    "piper: no voice configured (tts.piper.model_file is empty); "
                    "nothing is downloaded automatically"
                )
            else:
                try:
                    providers.append(
                        PiperProvider(
                            model_file=root / cfg.piper.model_file,
                            voice=cfg.piper.voice,
                            license=cfg.piper.license,
                            timeout_sec=cfg.piper.timeout_sec,
                        )
                    )
                except TTSError as e:
                    skipped.append(f"piper: {e}")
        elif name == "edge":
            if not cfg.edge.enabled:
                skipped.append("edge: disabled in config (tts.edge.enabled)")
            else:
                try:
                    providers.append(
                        EdgeTTSProvider(voice=cfg.edge.voice, license=cfg.edge.license, rate=cfg.edge.rate)
                    )
                except TTSError as e:
                    skipped.append(f"edge: {e}")
        elif name in RESERVED_SLOTS:
            skipped.append(f"{name}: reserved slot, not built")
        else:
            raise TTSError(f"unknown TTS provider {name!r} in settings (supported: piper, edge)")
    return providers, skipped
