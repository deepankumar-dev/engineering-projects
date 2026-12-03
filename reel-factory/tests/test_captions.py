import re

import pytest

from reelfactory.captions import (
    Cue,
    SceneText,
    ass_time,
    build_ass,
    build_cues,
    chunk_words,
    fit_chunks,
    fits,
    font_family,
    layout_cues,
    load_font,
    proportional_cues,
    wrap_lines,
)
from reelfactory.settings import get_settings
from reelfactory.stages.assemble import compute_timeline
from reelfactory.style import load_style
from reelfactory.synthetic import SAMPLE_HOOK, SAMPLE_SCENES

V = get_settings().video
BRAND = load_style().brand
FONT = BRAND.font_path
DANGLING = {
    "a",
    "an",
    "the",
    "of",
    "to",
    "in",
    "on",
    "at",
    "by",
    "for",
    "with",
    "from",
    "and",
    "or",
    "but",
    "which",
}


# ---------- chunking ----------


def test_chunks_are_balanced_and_lose_no_words():
    text = "one two three four five six seven eight nine ten."
    assert chunk_words(text, 6) == ["one two three four five", "six seven eight nine ten."]


def test_a_sentence_never_shares_a_chunk_with_the_next():
    assert chunk_words("Hello there. General Kenobi!", 6) == ["Hello there.", "General Kenobi!"]


def test_no_one_word_orphans():
    chunks = chunk_words("a b c d e f g", 6)  # 7 words: 4 + 3, never 6 + 1
    assert [len(c.split()) for c in chunks] == [4, 3]


def test_a_chunk_does_not_end_on_a_dangling_function_word():
    text = (
        "Instead of hiding the repair, the golden seams are left visible, which turns damage into decoration."
    )
    chunks = chunk_words(text, 6)
    assert " ".join(chunks) == text
    for c in chunks[:-1]:
        assert c.split()[-1].lower().strip(".,;:!?") not in DANGLING, chunks


def test_empty_text_has_no_chunks():
    assert chunk_words("", 6) == [] and chunk_words("   ", 6) == []


def test_chunks_stay_close_to_the_word_limit():
    for _caption, voice in SAMPLE_SCENES:
        for c in chunk_words(voice, V.caption_max_words):
            assert len(c.split()) <= V.caption_max_words + 2


# ---------- wrapping and fitting (real font metrics) ----------


def test_wrapped_lines_fit_the_width_and_keep_every_word():
    font = load_font(FONT, V.caption_font_size)
    text = "Kintsugi mends broken pottery with lacquer and powdered gold"
    lines = wrap_lines(text, font, 600)
    assert " ".join(lines) == text and len(lines) > 1
    assert all(font.getlength(line) <= 600 for line in lines)


def test_one_huge_word_gets_its_own_overlong_line_and_does_not_fit():
    font = load_font(FONT, V.caption_font_size)
    word = "Pneumonoultramicroscopicsilicovolcanoconiosis"
    assert wrap_lines(f"a {word} b", font, 400) == ["a", word, "b"]
    assert not fits(word, font, 400, 5)


def test_fit_chunks_guarantee_every_chunk_fits_the_screen():
    font = load_font(FONT, V.caption_font_size)
    width = V.frame_size - 32
    long_text = " ".join(["extraordinarily"] * 14) + "."
    for text in [v for _c, v in SAMPLE_SCENES] + [long_text]:
        for chunk in fit_chunks(text, font, width, V.caption_max_words, V.caption_max_lines):
            assert fits(chunk, font, width, V.caption_max_lines), chunk


def test_fit_chunks_splits_further_when_words_are_wide():
    font = load_font(FONT, V.caption_font_size)
    text = "extraordinarily extraordinarily extraordinarily extraordinarily extraordinarily"
    chunks = fit_chunks(text, font, 920, 6, 2)
    assert len(chunks) > 1 and " ".join(chunks) == text


# ---------- timing ----------


def test_proportional_cues_tile_the_scene_exactly():
    cues = proportional_cues(["aa", "bbbb"], 2.0, 3.0)
    assert cues[0].start == 2.0 and cues[0].end == pytest.approx(3.0)  # 2 of 6 characters
    assert cues[1].start == cues[0].end and cues[1].end == 5.0  # exactly start+duration, no float drift
    assert [c.kind for c in cues] == ["sub", "sub"]


def test_proportional_cues_edge_cases():
    assert proportional_cues([], 1.0, 2.0) == []
    only = proportional_cues(["hello"], 1.0, 2.5)
    assert (only[0].start, only[0].end) == (1.0, 3.5)


def scene_texts(secs=(5.2, 5.8, 5.4)):
    return [SceneText(c, v, d) for (c, v), d in zip(SAMPLE_SCENES, secs, strict=True)]


def test_cue_timeline_matches_the_assemble_timeline():
    tl = compute_timeline(2.6, [5.2, 5.8, 5.4], V.tail_sec)
    cues = build_cues(SAMPLE_HOOK, 2.6, scene_texts(), V.tail_sec, V, FONT)

    hook = cues[0]
    assert (hook.kind, hook.start) == ("hook", 0.0)  # the hook is spoken from t=0
    assert hook.end == pytest.approx(2.6 + V.tail_sec)

    titles = [c for c in cues if c.kind == "title"]
    assert [t.start for t in titles] == pytest.approx(list(tl.scene_starts))
    for scene_no, (start, secs) in enumerate(zip(tl.scene_starts, tl.scene_secs, strict=True)):
        subs = [c for c in cues if c.kind == "sub" and start - 1e-9 <= c.start < start + secs]
        assert subs[0].start == pytest.approx(start)  # speech captions start with the speech
        assert subs[-1].end == pytest.approx(start + secs)  # and end when it ends, before the tail
        assert titles[scene_no].end == pytest.approx(start + secs + V.tail_sec)
    assert max(c.end for c in cues) == pytest.approx(tl.total)


def test_scene_subtitles_never_overlap():
    subs = [c for c in build_cues(SAMPLE_HOOK, 2.6, scene_texts(), V.tail_sec, V, FONT) if c.kind == "sub"]
    for a, b in zip(subs, subs[1:], strict=False):
        assert a.end <= b.start + 1e-9


# ---------- layout: nothing leaves the safe zones ----------


def test_every_cue_stays_inside_the_safe_zones():
    cues = build_cues(SAMPLE_HOOK, 2.6, scene_texts(), V.tail_sec, V, FONT)
    zone_top, zone_bottom = V.caption_zone
    for box in layout_cues(cues, V, FONT):
        assert box.x0 >= V.safe_side and box.x1 <= V.width - V.safe_side, box
        assert box.y0 >= zone_top and box.y1 <= zone_bottom, box
        assert box.y0 >= V.safe_top and box.y1 <= V.height - V.safe_bottom


def test_title_sits_above_the_subtitle():
    cues = [Cue(0, 1, "Mended with gold", "title"), Cue(0, 1, "Kintsugi mends broken pottery", "sub")]
    title, sub = layout_cues(cues, V, FONT)
    assert title.y1 <= sub.y0


def test_a_long_hook_shrinks_to_fit_instead_of_overflowing():
    short = layout_cues([Cue(0, 1, "Why gold?", "hook")], V, FONT)[0]
    longest = "word " * 27 + "end"  # ~140 characters
    long_box = layout_cues([Cue(0, 1, longest.strip(), "hook")], V, FONT)[0]
    assert long_box.font_size < short.font_size
    zone_top, zone_bottom = V.caption_zone
    assert long_box.y0 >= zone_top and long_box.y1 <= zone_bottom


def test_text_that_cannot_fit_is_an_error_not_a_silent_overflow():
    with pytest.raises(ValueError, match="does not fit"):
        layout_cues([Cue(0, 1, "Pneumonoultramicroscopicsilicovolcanoconiosis" * 3, "sub")], V, FONT)


def test_a_title_must_be_one_line():
    with pytest.raises(ValueError, match="single line"):
        layout_cues([Cue(0, 1, "A title that is far too long to ever fit on one line", "title")], V, FONT)


# ---------- the .ass file ----------


@pytest.mark.parametrize(
    ("t", "expected"),
    [
        (0, "0:00:00.00"),
        (1.5, "0:00:01.50"),
        (61.234, "0:01:01.23"),
        (3725.0, "1:02:05.00"),
        (-1, "0:00:00.00"),
    ],
)
def test_ass_time(t, expected):
    assert ass_time(t) == expected


def test_ass_file_structure():
    cues = build_cues(SAMPLE_HOOK, 2.6, scene_texts(), V.tail_sec, V, FONT)
    ass = build_ass(cues, V, BRAND)
    assert f"PlayResX: {V.width}" in ass and f"PlayResY: {V.height}" in ass
    assert "WrapStyle: 2" in ass  # only our explicit line breaks
    assert ass.count("Dialogue:") == len(cues)
    for style in ("Hook", "Title", "Sub"):
        assert f"Style: {style}," in ass
    assert font_family(FONT) in ass
    first = next(line for line in ass.splitlines() if line.startswith("Dialogue:"))
    assert first.startswith("Dialogue: 0,0:00:00.00,0:00:02.95,Hook")  # the hook opens at t=0
    assert SAMPLE_HOOK.split()[0] in first


def test_ass_colours_are_written_in_bgr_order():
    ass = build_ass([Cue(0, 1, "Hi there", "sub")], V, BRAND)
    r, g, b = BRAND.text[1:3], BRAND.text[3:5], BRAND.text[5:7]
    assert f"&H00{b}{g}{r}&".upper() in ass
    accent = BRAND.accent  # distinct r/g/b so an RGB/BGR mix-up would be caught
    assert f"&H00{accent[5:7]}{accent[3:5]}{accent[1:3]}&".upper() in ass


def test_ass_positions_are_inside_the_caption_zone():
    cues = build_cues(SAMPLE_HOOK, 2.6, scene_texts(), V.tail_sec, V, FONT)
    zone_top, zone_bottom = V.caption_zone
    for line in build_ass(cues, V, BRAND).splitlines():
        m = re.search(r"\\pos\((\d+),(\d+)\)", line)
        if m:
            assert V.width / 2 == int(m.group(1)) and zone_top <= int(m.group(2)) <= zone_bottom


def test_ass_neutralises_override_syntax_in_text():
    text = "Evil {\\fs999}override and back\\slash"
    ass = build_ass([Cue(0, 1, text, "sub")], V, BRAND)
    dialogue = next(line for line in ass.splitlines() if line.startswith("Dialogue:"))
    body = dialogue.split(",,", 1)[1]
    assert "fs999}" not in body.split("}", 1)[1]  # the user's braces were turned into parentheses
    assert "(" in body and "back" in body and body.count("{") == 1  # only our own override block remains


def test_multi_line_cues_use_ass_line_breaks():
    ass = build_ass([Cue(0, 1, "Kintsugi mends broken pottery with lacquer", "sub")], V, BRAND)
    assert "\\N" in next(line for line in ass.splitlines() if line.startswith("Dialogue:"))
