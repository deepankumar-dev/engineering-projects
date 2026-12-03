from explainer.curriculum import get_lesson
from explainer.tutor import (
    build_feedback_prompt,
    export_curriculum,
    looks_on_topic,
    run_lesson_interactive,
)


def test_looks_on_topic_true_for_relevant_answer():
    lesson = get_lesson("functions")
    assert looks_on_topic(lesson, "def is_palindrome(text): return text == text[::-1]")


def test_looks_on_topic_false_for_unrelated_answer():
    lesson = get_lesson("functions")
    assert not looks_on_topic(lesson, "I like turtles")


def test_build_feedback_prompt_includes_lesson_and_answer():
    lesson = get_lesson("loops")
    system_prompt, user_prompt = build_feedback_prompt(lesson, "for i in range(1, 21): pass")
    assert "Python tutor" in system_prompt
    assert lesson.title in user_prompt
    assert "for i in range(1, 21): pass" in user_prompt


def test_export_curriculum_writes_one_file_per_lesson_plus_index(tmp_path):
    from explainer.curriculum import LESSONS

    written = export_curriculum(tmp_path)
    assert len(written) == len(LESSONS) + 1  # +1 for README index
    assert (tmp_path / "README.md").exists()
    assert (tmp_path / "01_variables.md").exists()


def test_run_lesson_interactive_skip_does_not_call_llm():
    lesson = get_lesson("strings")
    printed = []

    def fake_input(prompt):
        return "skip"

    run_lesson_interactive(lesson, model="unused-model", input_fn=fake_input, print_fn=printed.append)

    assert any("Skipped" in line for line in printed)


def test_run_lesson_interactive_off_topic_answer_shows_hint_before_feedback_call(monkeypatch):
    lesson = get_lesson("strings")
    printed = []

    def fake_input(prompt):
        return "banana"  # unrelated to the strings lesson's concepts

    def fake_get_feedback(lesson_arg, answer, model):
        return "mock feedback"

    monkeypatch.setattr("explainer.tutor.get_feedback", fake_get_feedback)
    run_lesson_interactive(lesson, model="unused-model", input_fn=fake_input, print_fn=printed.append)

    assert any("doesn't look like" in line for line in printed)
    assert any("mock feedback" in line for line in printed)
