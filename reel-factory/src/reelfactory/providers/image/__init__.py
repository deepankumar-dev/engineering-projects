"""Builds the configured image providers (those enabled and with credentials)."""

from __future__ import annotations

from reelfactory.providers.image.base import ImageError, ImageProvider
from reelfactory.providers.image.cloudflare import CloudflareImageProvider
from reelfactory.providers.image.pollinations import PollinationsImageProvider
from reelfactory.settings import Settings


def build_image_providers(settings: Settings) -> tuple[list[ImageProvider], list[str]]:
    """Providers in config order, plus a reason for every listed provider that was left out."""
    cfg = settings.images
    providers: list[ImageProvider] = []
    skipped: list[str] = []
    for name in cfg.providers:
        if name == "cloudflare":
            if not cfg.cloudflare.enabled:
                skipped.append("cloudflare: disabled in config")
                continue
            try:
                providers.append(
                    CloudflareImageProvider(
                        model=cfg.cloudflare.model,
                        steps=cfg.cloudflare.steps,
                        quota_markers=cfg.cloudflare.quota_markers,
                        timeout_sec=cfg.timeout_sec,
                    )
                )
            except ImageError as e:
                skipped.append(f"cloudflare: {e}")
        elif name == "pollinations":
            if not cfg.pollinations.enabled:
                skipped.append("pollinations: disabled in config (images.pollinations.enabled)")
                continue
            providers.append(
                PollinationsImageProvider(
                    base_url=cfg.pollinations.base_url,
                    width=cfg.size,
                    height=cfg.size,
                    min_interval_sec=cfg.pollinations.min_interval_sec,
                    timeout_sec=cfg.timeout_sec,
                )
            )
        else:
            raise ImageError(
                f"unknown image provider {name!r} in settings (supported: cloudflare, pollinations)"
            )
    return providers, skipped
