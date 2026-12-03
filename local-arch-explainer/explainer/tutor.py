"""Curriculum export and interactive lesson runner.

The LLM is only ever shown one lesson's fixed text plus the learner's own
answer -- it gives feedback grounded in that lesson, it never authors new
programming facts. A cheap deterministic keyword check runs first so a
clearly-empty or clearly-off-topic answer gets an instant nudge without
waiting on the model.
"""

from __future__ import annotations

from pathlib import Path

from explainer.curriculum import LESSONS, Lesson

FEEDBACK_SYSTEM_PROMPT = (
    "You are a patient Python tutor. You will be given one lesson's "
    "explanation, its exercise, and a learner's attempted answer. Give "
    "short, encouraging, concrete feedback: say what's right, and if "
    "something is wrong or missing, say exactly what to fix -- referencing "
    "only the concepts in the lesson provided. Do not introduce new syntax "
    "or concepts the lesson didn't cover. Keep it under 80 words."
)


TRACK_LABELS = {"fundamentals": "Fundamentals", "dsa": "Data Structures & Algorithms (LeetCode prep)"}


def export_curriculum(out_dir: str | Path) -> list[Path]:
    """Write one Markdown file per lesson plus a track-grouped index, return the paths written."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    index_lines = ["# Python Curriculum\n", "Basics through LeetCode-style data structures & algorithms.\n"]

    ordered = sorted(LESSONS, key=lambda l: l.order)
    current_track = None
    for lesson in ordered:
        if lesson.track != current_track:
            current_track = lesson.track
            index_lines.append(f"\n## {TRACK_LABELS.get(current_track, current_track)}\n")

        filename = f"{lesson.order:02d}_{lesson.id}.md"
        file_path = out_path / filename
        file_path.write_text(lesson.as_markdown(), encoding="utf-8")
        written.append(file_path)
        index_lines.append(f"{lesson.order}. [{lesson.title}]({filename})")

    index_path = out_path / "README.md"
    index_path.write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    written.append(index_path)

    return written


def looks_on_topic(lesson: Lesson, answer: str) -> bool:
    """Cheap pre-check: does the answer mention any concept keyword from the lesson?"""
    lowered = answer.lower()
    return any(concept.lower() in lowered for concept in lesson.concepts)


def build_feedback_prompt(lesson: Lesson, answer: str) -> tuple[str, str]:
    user_prompt = (
        f"Lesson: {lesson.title}\n\n"
        f"Explanation given to the learner:\n{lesson.explanation}\n\n"
        f"Exercise given to the learner:\n{lesson.exercise}\n\n"
        f"Learner's answer:\n{answer}\n\n"
        "Give feedback on this answer."
    )
    return FEEDBACK_SYSTEM_PROMPT, user_prompt


def get_feedback(lesson: Lesson, answer: str, model: str, timeout: float = 60.0) -> str:
    try:
        import ollama
    except ImportError as exc:
        raise RuntimeError(
            "The 'ollama' Python package isn't installed. Install it with 'pip install ollama'."
        ) from exc

    system_prompt, user_prompt = build_feedback_prompt(lesson, answer)

    try:
        response = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options={"temperature": 0.3},
        )
    except Exception as exc:
        raise RuntimeError(
            f"Failed to reach Ollama or run model '{model}'. Is 'ollama serve' "
            f"running and is the model pulled? Underlying error: {exc}"
        ) from exc

    return response["message"]["content"].strip()


def run_lesson_interactive(lesson: Lesson, model: str, input_fn=input, print_fn=print) -> None:
    print_fn(f"\n{'=' * 70}")
    print_fn(f"Lesson {lesson.order}: {lesson.title}")
    print_fn("=" * 70)
    print_fn(f"\n{lesson.explanation}\n")
    print_fn("Example:")
    print_fn(lesson.example_code)
    print_fn(f"\nExercise:\n{lesson.exercise}\n")

    answer = input_fn("Your answer (or code) -- press Enter twice when done, or type 'skip': ")
    if answer.strip().lower() == "skip":
        print_fn(f"Skipped. Hint if you want it later: {lesson.hint}")
        return

    if not looks_on_topic(lesson, answer):
        print_fn(f"\nThat doesn't look like it's using this lesson's ideas yet. Hint: {lesson.hint}")

    print_fn("\nGetting feedback...\n")
    try:
        feedback = get_feedback(lesson, answer, model=model)
        print_fn(feedback)
    except RuntimeError as exc:
        print_fn(f"[feedback unavailable] {exc}")
        print_fn(f"Hint: {lesson.hint}")


def run_curriculum_interactive(lessons: list[Lesson], model: str, input_fn=input, print_fn=print) -> None:
    ordered = sorted(lessons, key=lambda l: l.order)
    for lesson in ordered:
        run_lesson_interactive(lesson, model=model, input_fn=input_fn, print_fn=print_fn)
        if lesson is not ordered[-1]:
            cont = input_fn("\nPress Enter to continue to the next lesson, or type 'quit' to stop: ")
            if cont.strip().lower() == "quit":
                break
