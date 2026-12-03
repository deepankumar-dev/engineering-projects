"""Real end-to-end test against a live Ollama server.

Every other test exercises narrator.py only up to build_prompt() -- the
static-analysis facts, condensed correctly, prompt built correctly -- but
never actually calls narrate() against a running model. That's the one path
in the whole project with no test coverage at all, because it needs Ollama
running locally with the model pulled. Skipped automatically (not failed)
when that's not the case, so the rest of the suite stays runnable anywhere.
"""

from __future__ import annotations

import pytest

from explainer.narrator import DEFAULT_MODEL, narrate
from explainer.profile_builder import build_profile

from .conftest import FIXTURE_ROOT


def _ollama_ready(model: str) -> bool:
    try:
        import ollama
        response = ollama.list()
    except Exception:
        return False

    models = response.get("models", []) if isinstance(response, dict) else getattr(response, "models", [])
    names = []
    for m in models:
        name = m.get("model") if isinstance(m, dict) else getattr(m, "model", None)
        if name:
            names.append(name)
    return model in names


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not _ollama_ready(DEFAULT_MODEL),
        reason=f"Ollama not reachable or '{DEFAULT_MODEL}' not pulled",
    ),
]


def test_narrate_simple_depth_returns_nonempty_prose():
    profile = build_profile(FIXTURE_ROOT)
    explanation = narrate(profile, depth="simple", timeout=60.0)

    assert isinstance(explanation, str)
    assert len(explanation.strip()) > 20


def test_narrate_never_invents_a_library_not_in_the_facts():
    # main.py only pulls in flask + requests -- a model hallucinating an
    # unrelated well-known library (e.g. django, a common false-friend for
    # "web framework") would indicate the narrator is guessing rather than
    # grounding in the condensed facts it was given.
    profile = build_profile(FIXTURE_ROOT)
    explanation = narrate(profile, depth="intermediate", timeout=60.0)

    assert "django" not in explanation.lower()
