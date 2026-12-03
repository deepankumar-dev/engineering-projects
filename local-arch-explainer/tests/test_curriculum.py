import ast

from explainer.curriculum import LESSONS, get_lesson, list_topics, list_topics_by_track


def test_lesson_ids_are_unique():
    ids = [lesson.id for lesson in LESSONS]
    assert len(ids) == len(set(ids))


def test_lesson_orders_are_unique_and_sequential():
    orders = sorted(lesson.order for lesson in LESSONS)
    assert orders == list(range(1, len(LESSONS) + 1))


def test_every_lesson_has_required_content():
    for lesson in LESSONS:
        assert lesson.title
        assert lesson.explanation
        assert lesson.example_code
        assert lesson.exercise
        assert lesson.concepts
        assert lesson.hint


def test_get_lesson_found_and_not_found():
    assert get_lesson("variables") is not None
    assert get_lesson("not-a-real-topic") is None


def test_list_topics_matches_lesson_count_and_is_ordered():
    topics = list_topics()
    assert len(topics) == len(LESSONS)
    assert topics[0][0] == "variables"


def test_lesson_markdown_contains_all_sections():
    lesson = get_lesson("functions")
    md = lesson.as_markdown()
    assert "# 8. Functions" in md
    assert "## Example" in md
    assert "## Exercise" in md
    assert "<details>" in md


def test_all_example_code_is_syntactically_valid_python():
    for lesson in LESSONS:
        try:
            ast.parse(lesson.example_code)
        except SyntaxError as exc:
            raise AssertionError(f"invalid example_code in lesson '{lesson.id}': {exc}") from exc


def test_curriculum_covers_fundamentals_and_dsa_tracks():
    tracks = {lesson.track for lesson in LESSONS}
    assert tracks == {"fundamentals", "dsa"}


def test_list_topics_by_track_groups_and_preserves_order():
    grouped = list_topics_by_track()
    track_names = [track for track, _ in grouped]
    assert track_names == ["fundamentals", "dsa"]

    fundamentals_ids = [topic_id for topic_id, _ in dict(grouped)["fundamentals"]]
    assert fundamentals_ids[0] == "variables"

    dsa_ids = [topic_id for topic_id, _ in dict(grouped)["dsa"]]
    assert dsa_ids[0] == "big-o"
    assert "dynamic-programming" in dsa_ids
