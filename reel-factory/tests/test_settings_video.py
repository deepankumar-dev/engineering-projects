"""Video geometry and limits come from config; bad combinations fail at load, not mid-render."""

import pytest
from pydantic import ValidationError

from reelfactory.settings import Settings, VideoSettings, get_settings
from reelfactory.style import BrandStyle, load_style


def test_shipped_values_match_the_agreed_design():
    v = get_settings().video
    assert (v.width, v.height, v.fps) == (1080, 1920, 30)
    assert (v.safe_top, v.safe_bottom, v.safe_side) == (250, 380, 64)
    assert (get_settings().target_duration_sec, v.min_sec, v.max_sec) == (20, 8, 45)


def test_derived_geometry():
    v = get_settings().video
    assert (v.frame_x, v.frame_y) == (64 + 6, 250 + 6)  # the 6px ring sits INSIDE the safe margins
    assert v.frame_size == 1080 - 2 * 70 == 940
    top, bottom = v.caption_zone
    assert top == 256 + 940 + 36 and bottom == 1920 - 380
    assert bottom - top >= 220  # room for a title plus a few caption lines


def test_picture_window_stays_inside_the_safe_zones():
    v = get_settings().video
    ring = v.window_border
    assert v.frame_y - ring >= v.safe_top and v.frame_x - ring >= v.safe_side  # ring included
    assert v.frame_x + v.frame_size + ring <= v.width - v.safe_side
    assert v.caption_zone[1] <= v.height - v.safe_bottom


@pytest.mark.parametrize(
    "bad",
    [
        {"safe_side": 600},  # no room for the picture
        {"safe_bottom": 900},  # caption zone vanishes
        {"safe_top": 600},
        {"min_sec": 50},  # min >= max
        {"width": 50},
    ],
)
def test_impossible_geometry_is_rejected_at_load(bad):
    with pytest.raises(ValidationError):
        VideoSettings(**bad)


def test_target_duration_must_sit_inside_the_limits():
    with pytest.raises(ValidationError, match="target_duration_sec"):
        Settings(allowed_source_domains=["wikipedia.org"], target_duration_sec=60)
    with pytest.raises(ValidationError, match="target_duration_sec"):
        Settings(allowed_source_domains=["wikipedia.org"], target_duration_sec=5)
    Settings(allowed_source_domains=["wikipedia.org"], target_duration_sec=30)


def test_unknown_video_keys_are_rejected():
    with pytest.raises(ValidationError):
        VideoSettings(safe_topp=1)  # a typo must not be silently ignored


def test_style_loads_and_font_exists():
    brand = load_style().brand
    assert brand.font_path.exists() and brand.font_path.suffix == ".ttf"


@pytest.mark.parametrize("bad", ["red", "#12345", "#gggggg", "123456"])
def test_brand_colors_must_be_hex(bad):
    base = load_style().brand.model_dump()
    base["accent"] = bad
    with pytest.raises(ValidationError, match="#rrggbb"):
        BrandStyle(**base)
