import pytest

from explainer.narrator import DEPTH_LEVELS, build_prompt
from explainer.profile_builder import build_profile

from .conftest import FIXTURE_ROOT, JS_FIXTURE_ROOT


def test_build_prompt_rejects_unknown_depth():
    profile = build_profile(FIXTURE_ROOT)
    with pytest.raises(ValueError):
        build_prompt(profile, "not-a-real-depth")


def test_build_prompt_includes_facts_not_raw_source():
    profile = build_profile(FIXTURE_ROOT)
    _, user_prompt = build_prompt(profile, "intermediate")

    assert "Entry points: main.py" in user_prompt
    assert "flask" in user_prompt
    # The LLM should only ever see condensed facts, never a source line.
    assert "import flask" not in user_prompt


def test_build_prompt_works_for_every_depth_level():
    profile = build_profile(FIXTURE_ROOT)
    for depth in DEPTH_LEVELS:
        system_prompt, user_prompt = build_prompt(profile, depth)
        assert system_prompt
        assert user_prompt


def test_build_prompt_reports_js_language_and_files():
    profile = build_profile(JS_FIXTURE_ROOT)
    _, user_prompt = build_prompt(profile, "simple")
    assert "Language: JavaScript/TypeScript" in user_prompt
    assert "Entry points: index.js" in user_prompt
