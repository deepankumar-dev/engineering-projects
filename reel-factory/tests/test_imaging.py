import io

import pytest
from PIL import Image

from reelfactory.imaging import (
    ImageRejected,
    contact_sheet,
    cover_square,
    region_stddev,
    render_frame,
    validate_image,
)
from reelfactory.settings import get_settings
from reelfactory.style import load_style, rgb
from reelfactory.synthetic import gradient_image

V = get_settings().video
BRAND = load_style().brand


def png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------- validate_image: free generators return junk sometimes ----------


def test_a_normal_picture_is_accepted():
    img = validate_image(png_bytes(gradient_image(768, (200, 80, 60), (30, 120, 140))))
    assert img.size == (768, 768) and img.mode == "RGB"


def test_garbage_bytes_are_rejected():
    with pytest.raises(ImageRejected, match="not a decodable image"):
        validate_image(b"<html>rate limit exceeded</html>")


def test_a_truncated_png_is_rejected():
    data = png_bytes(gradient_image(768, (200, 80, 60), (30, 120, 140)))
    with pytest.raises(ImageRejected):
        validate_image(data[: len(data) // 2])


def test_too_small_is_rejected():
    with pytest.raises(ImageRejected, match="smaller than 512px"):
        validate_image(png_bytes(gradient_image(256, (200, 80, 60), (30, 120, 140))))


@pytest.mark.parametrize("colour", [(0, 0, 0), (255, 255, 255), (123, 45, 67)])
def test_blank_pictures_are_rejected(colour):
    with pytest.raises(ImageRejected, match="blank"):
        validate_image(png_bytes(Image.new("RGB", (768, 768), colour)))


def test_min_side_is_configurable():
    validate_image(png_bytes(gradient_image(256, (200, 80, 60), (30, 120, 140))), min_side=200)


# ---------- cover_square ----------


@pytest.mark.parametrize("size", [(1024, 576), (576, 1024), (800, 800)])
def test_cover_square_crops_from_the_centre(size):
    img = Image.new("RGB", size, (255, 0, 0))
    w, h = size
    s = min(w, h)
    # paint the centre square blue: it must be exactly what survives the crop
    img.paste((0, 0, 255), ((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
    out = cover_square(img, 300)
    assert out.size == (300, 300)
    assert out.getpixel((0, 0)) == (0, 0, 255) and out.getpixel((299, 299)) == (0, 0, 255)


# ---------- the branded frame: gradient + ring, with a transparent rounded window ----------


@pytest.fixture(scope="module")
def frame():
    return render_frame(V, BRAND)


def test_frame_is_canvas_sized_rgba(frame):
    assert frame.size == (V.width, V.height) and frame.mode == "RGBA"


def test_window_is_transparent_and_everything_else_is_opaque(frame):
    cx, cy = V.frame_x + V.frame_size // 2, V.frame_y + V.frame_size // 2
    assert frame.getpixel((cx, cy))[3] == 0  # the picture shows through here
    for x, y in [(5, 5), (V.width - 5, V.height - 5), (V.width // 2, 100), (V.width // 2, V.height - 100)]:
        assert frame.getpixel((x, y))[3] == 255, (x, y)


def test_window_corners_are_rounded(frame):
    # the square's exact corner pixel is outside a rounded window, so it stays opaque...
    assert frame.getpixel((V.frame_x, V.frame_y))[3] > 200
    # ...while a point just inside the arc is transparent
    inset = BRAND.window_radius // 3 + 8
    assert frame.getpixel((V.frame_x + inset, V.frame_y + inset))[3] == 0


def test_there_is_an_accent_ring_around_the_window(frame):
    x = V.frame_x + V.frame_size // 2
    y = V.frame_y - V.window_border // 2 - 1  # inside the ring, just above the window edge
    r, g, b, a = frame.getpixel((x, y))
    assert a == 255 and (r, g, b) == pytest.approx(rgb(BRAND.accent), abs=12)


def test_background_is_a_vertical_gradient(frame):
    top, bottom = frame.getpixel((10, 10))[:3], frame.getpixel((10, V.height - 10))[:3]
    assert top != bottom
    assert top == pytest.approx(rgb(BRAND.background_top), abs=6)
    assert bottom == pytest.approx(rgb(BRAND.background_bottom), abs=6)


def test_nothing_but_background_below_the_window(frame):
    """The caption zone is drawn by the video; the static frame must not put anything bright there."""
    zone_top, _ = V.caption_zone
    strip = frame.crop((0, zone_top, V.width, V.height)).convert("L")
    assert strip.getextrema()[1] < 80


# ---------- contact sheet / stddev ----------


def test_contact_sheet_layout():
    tiles = [Image.new("RGB", (1080, 1920), (i * 40, 10, 10)) for i in range(3)]
    sheet = contact_sheet(tiles, tile_width=200, gap=10)
    assert sheet.size == (3 * 200 + 4 * 10, round(1920 * 200 / 1080) + 20)


def test_contact_sheet_needs_images():
    with pytest.raises(ValueError):
        contact_sheet([])


def test_region_stddev_tells_flat_from_busy():
    flat = Image.new("RGB", (100, 100), (90, 90, 90))
    busy = gradient_image(100, (0, 0, 0), (255, 255, 255))
    assert region_stddev(flat, (0, 0, 100, 100)) < 1
    assert region_stddev(busy, (0, 0, 100, 100)) > 30
