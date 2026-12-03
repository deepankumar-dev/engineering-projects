import pytest

from reelfactory.blocklist import blocked_terms_for, find_blocked, load_blocked_terms
from reelfactory.settings import get_settings

TERMS = ["Disney", "Mickey Mouse", "Spider-Man", "Sonic", "McDonald's"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a Disney style castle", ["Disney"]),
        ("a DISNEY castle", ["Disney"]),
        ("mickey   mouse waving", ["Mickey Mouse"]),
        ("spider-man on a roof", ["Spider-Man"]),
        ("outside McDonald’s at night", ["McDonald's"]),  # curly apostrophe normalizes
        ("a bowl, flat illustration", []),
        ("an ultrasonic scanner", []),  # whole words only
        ("Sonic's speed", ["Sonic"]),
    ],
)
def test_find_blocked(text, expected):
    assert find_blocked(text, TERMS) == expected


def test_load_ignores_comments_and_blanks(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text("# header\n\nDisney\n  Pixar  \n# more\n")
    assert load_blocked_terms(f) == ["Disney", "Pixar"]


def test_empty_or_missing_blocklist_fails_closed(tmp_path):
    (tmp_path / "e.txt").write_text("# only comments\n")
    with pytest.raises(ValueError, match="no terms"):
        load_blocked_terms(tmp_path / "e.txt")
    with pytest.raises(FileNotFoundError):
        load_blocked_terms(tmp_path / "nope.txt")


def test_shipped_blocklist_loads_and_blocks_obvious_names():
    terms = blocked_terms_for(get_settings())
    assert len(terms) > 20
    assert find_blocked("Mickey Mouse and Mario", terms) == ["Mickey Mouse", "Mario"]
