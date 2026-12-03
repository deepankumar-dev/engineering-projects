"""Pillow helpers: validate generated pictures, draw the branded frame, build the preview sheet."""

from __future__ import annotations

import io
from collections.abc import Sequence

from PIL import Image, ImageChops, ImageDraw, ImageStat, UnidentifiedImageError

from reelfactory.settings import VideoSettings
from reelfactory.style import BrandStyle, rgb


class ImageRejected(Exception):
    """A generated picture is unusable (not an image, too small, blank)."""


# What a provider may hand back. Anything else (HTML error pages, GIF, SVG, ...) is rejected.
ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
MAX_PIXELS = 4096 * 4096  # checked from the header, BEFORE decoding, so a tiny file can't claim a huge canvas


def validate_image(data: bytes, min_side: int = 512) -> Image.Image:
    """Decode and sanity-check generator output. Free image models sometimes return junk or blank frames.

    The bytes are sniffed by Pillow (the file's real format, never a name or Content-Type), the format must
    be one of ALLOWED_FORMATS, and the size is checked from the header before any pixel is decoded.
    """
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        if fmt not in ALLOWED_FORMATS:
            raise ImageRejected(
                f"not an accepted image type (found {fmt or 'unknown'}; allowed JPEG, PNG, WEBP)"
            )
        if img.size[0] * img.size[1] > MAX_PIXELS:
            raise ImageRejected(f"image claims {img.size[0]}x{img.size[1]} pixels; refusing to decode")
        if getattr(img, "n_frames", 1) > 1:
            raise ImageRejected("animated images are not accepted")
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as e:
        raise ImageRejected(f"not a decodable image: {type(e).__name__}") from e
    if min(img.size) < min_side:
        raise ImageRejected(f"image is {img.size[0]}x{img.size[1]}; smaller than {min_side}px on a side")
    rgb_img = img.convert("RGB")  # also drops alpha, palettes and any embedded metadata
    if ImageStat.Stat(rgb_img.convert("L")).stddev[0] < 4.0:
        raise ImageRejected("image is blank or nearly uniform")
    return rgb_img


def normalize_image(data: bytes, min_side: int = 512) -> bytes:
    """Validate provider output, then re-encode it as a clean PNG (what gets stored and rendered).

    Re-encoding means whatever the provider sent (JPEG, WebP, odd metadata) is not kept; only decoded
    pixels are.
    """
    out = io.BytesIO()
    validate_image(data, min_side).save(out, format="PNG")
    return out.getvalue()


def cover_square(img: Image.Image, side: int) -> Image.Image:
    """Centre-crop to a square, then resize to side x side (what the picture window shows)."""
    w, h = img.size
    s = min(w, h)
    box = ((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)
    return img.crop(box).resize((side, side), Image.Resampling.LANCZOS)


def _window_mask(video: VideoSettings, radius: int, grow: int = 0, supersample: int = 3) -> Image.Image:
    """Rounded-rectangle mask of the picture window (optionally grown, for the border ring)."""
    k = supersample
    x0, y0 = video.frame_x - grow, video.frame_y - grow
    x1, y1 = video.frame_x + video.frame_size + grow, video.frame_y + video.frame_size + grow
    big = Image.new("L", (video.width * k, video.height * k), 0)
    ImageDraw.Draw(big).rounded_rectangle(
        (x0 * k, y0 * k, x1 * k - 1, y1 * k - 1), radius=(radius + grow) * k, fill=255
    )
    return big.resize((video.width, video.height), Image.Resampling.LANCZOS)


def render_frame(video: VideoSettings, brand: BrandStyle) -> Image.Image:
    """The static layer over the moving picture: gradient background + accent ring, with a
    transparent rounded window where the picture shows through. Overlaid ONCE on the whole video."""
    w, h = video.width, video.height
    top = Image.new("RGB", (w, h), rgb(brand.background_top))
    bottom = Image.new("RGB", (w, h), rgb(brand.background_bottom))
    gradient = Image.linear_gradient("L").resize(
        (w, h), Image.Resampling.BILINEAR
    )  # black top -> white bottom
    base = Image.composite(bottom, top, gradient)

    window = _window_mask(video, brand.window_radius)
    if video.window_border > 0:
        ring = ImageChops.subtract(_window_mask(video, brand.window_radius, grow=video.window_border), window)
        base.paste(Image.new("RGB", (w, h), rgb(brand.accent)), mask=ring)
    frame = base.convert("RGBA")
    frame.putalpha(ImageChops.invert(window))  # transparent inside the window
    return frame


def contact_sheet(images: Sequence[Image.Image], tile_width: int = 360, gap: int = 12) -> Image.Image:
    """The preview a human looks at before approving: sampled frames side by side."""
    if not images:
        raise ValueError("contact_sheet needs at least one image")
    scaled = [
        im.convert("RGB").resize((tile_width, round(im.height * tile_width / im.width))) for im in images
    ]
    sheet = Image.new(
        "RGB",
        (len(scaled) * tile_width + (len(scaled) + 1) * gap, max(i.height for i in scaled) + 2 * gap),
        (24, 24, 24),
    )
    for n, im in enumerate(scaled):
        sheet.paste(im, (gap + n * (tile_width + gap), gap))
    return sheet


def region_stddev(img: Image.Image, box: tuple[int, int, int, int]) -> float:
    """Standard deviation of brightness inside `box` (used to prove the picture window is not blank)."""
    return float(ImageStat.Stat(img.convert("L").crop(box)).stddev[0])
