"""LIVE checks of the picture and narration providers. Deselected by default (`-m 'not live'`), skipped
whenever CI=true, and each one skips itself when its credentials or voice are not set up.

Run on your own machine, e.g.:   python -m pytest -m live -s tests/test_live_media.py
Each test PRINTS what it learned (reply shape, sizes, timings): paste that output back when you report.

These spend free quota (one Cloudflare picture) or call an unofficial service (edge-tts); read the notes.
"""

from __future__ import annotations

import importlib.util
import io
import os
import time

import pytest
from PIL import Image

from reelfactory import media
from reelfactory.imaging import normalize_image
from reelfactory.providers.image import build_image_providers
from reelfactory.providers.image.cloudflare import CloudflareImageProvider
from reelfactory.providers.tts import build_tts_providers
from reelfactory.providers.tts.edge import EdgeTTSProvider
from reelfactory.settings import get_settings
from reelfactory.stages.voice import check_clip, default_measure

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("CI", "").lower() == "true", reason="live tests never run in CI"),
]

S = get_settings()
PROMPT = f"a small ceramic bowl on a wooden table, flat vector illustration, {S.images.variant_hints[0]}"
LINE = (
    "Kintsugi mends broken pottery with lacquer and powdered gold, so the cracks become part of the design."
)


def test_cloudflare_flux_returns_a_usable_picture_and_reports_its_reply_shape(tmp_path):
    """Needs CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN. Spends a little of the 10,000 neurons/day."""
    if not (os.environ.get("CLOUDFLARE_ACCOUNT_ID") and os.environ.get("CLOUDFLARE_API_TOKEN")):
        pytest.skip("set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN to run this")
    cfg = S.images.cloudflare
    provider = CloudflareImageProvider(
        model=cfg.model, steps=cfg.steps, quota_markers=cfg.quota_markers, timeout_sec=S.images.timeout_sec
    )
    started = time.monotonic()
    data = provider.generate(PROMPT, variant=0)
    took = time.monotonic() - started
    png = normalize_image(data, S.images.min_side)
    img = Image.open(io.BytesIO(png))
    sniffed = Image.open(io.BytesIO(data)).format
    print(f"\n[cloudflare] reply shape: {provider.last_response_shape!r}")
    print(
        f"[cloudflare] provider sent {sniffed}, {img.size[0]}x{img.size[1]}, {len(data)} bytes; {took:.1f}s"
    )
    out = tmp_path / "cloudflare_test.png"
    out.write_bytes(png)
    print(f"[cloudflare] saved for you to look at: {out}")
    assert provider.last_response_shape in {"top-level image", "result.image", "raw image bytes"}


def test_pollinations_is_off_unless_you_turn_it_on_and_ask_for_this_test(tmp_path):
    """Anonymous Pollinations is throttled (~1 request per 15 s); its terms are unreviewed. Opt in."""
    if os.environ.get("REELFACTORY_LIVE_POLLINATIONS") != "1":
        pytest.skip("set REELFACTORY_LIVE_POLLINATIONS=1 to run this (and read the terms first)")
    cfg = S.model_copy(deep=True)
    cfg.images.pollinations.enabled = True
    cfg.images.providers = ["pollinations"]
    providers, _ = build_image_providers(cfg)
    started = time.monotonic()
    data = providers[0].generate(PROMPT, variant=0)
    png = normalize_image(data, cfg.images.min_side)
    print(
        f"\n[pollinations] {len(data)} bytes in {time.monotonic() - started:.1f}s, "
        f"sniffed {Image.open(io.BytesIO(data)).format}"
    )
    (tmp_path / "pollinations_test.png").write_bytes(png)
    print(f"[pollinations] saved: {tmp_path / 'pollinations_test.png'}")


def test_piper_speaks_a_line_that_passes_the_clip_checks(tmp_path):
    """Needs `pip install -e '.[tts]'` and a voice set under tts.piper (nothing is downloaded for you)."""
    if importlib.util.find_spec("piper") is None:
        pytest.skip("piper-tts is not installed (pip install -e '.[tts]')")
    providers, skipped = build_tts_providers(S)
    piper = next((p for p in providers if p.name == "piper"), None)
    if piper is None:
        pytest.skip(f"no Piper voice configured: {skipped}")
    out = tmp_path / "piper_test.wav"
    started = time.monotonic()
    piper.synthesize(LINE, out)
    took = time.monotonic() - started
    seconds = check_clip(out, LINE, S.tts, default_measure())
    print(f"\n[piper] voice {piper.voice!r}, license {piper.license!r}")
    print(
        f"[piper] {seconds:.2f}s of audio in {took:.1f}s "
        f"({len(LINE.split()) / seconds:.1f} words/s); saved: {out}"
    )
    assert media.audio_peak_db(out) > S.tts.min_peak_db


def test_edge_tts_speaks_with_word_boundaries_if_you_explicitly_ask_for_it(tmp_path):
    """OFF by default. Calls an unofficial Microsoft online service; may be blocked or change. Never in CI."""
    if os.environ.get("REELFACTORY_LIVE_EDGE") != "1":
        pytest.skip("set REELFACTORY_LIVE_EDGE=1 to run this (unofficial service; read its terms first)")
    if importlib.util.find_spec("edge_tts") is None:
        pytest.skip("edge-tts is not installed (pip install -e '.[edge]')")
    provider = EdgeTTSProvider(voice=S.tts.edge.voice, license=S.tts.edge.license, rate=S.tts.edge.rate)
    out = tmp_path / "edge_test.mp3"
    provider.synthesize(LINE, out)
    seconds = check_clip(out, LINE, S.tts, default_measure())
    print(
        f"\n[edge-tts] voice {provider.voice!r}: {seconds:.2f}s "
        f"({len(LINE.split()) / seconds:.1f} words/s); saved: {out}"
    )
