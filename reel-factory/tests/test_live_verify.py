"""Measures the REAL semantic layer against planted false claims. Run: pytest -m live -s

These claims contain no new numbers or names, so only the LLM layer can catch them.
Needs GEMINI_API_KEY. Costs 2 LLM calls per attempt (llm_passes=2).
"""

from functools import partial

import pytest

from reelfactory.blocklist import blocked_terms_for
from reelfactory.providers.llm import build_providers
from reelfactory.settings import get_settings
from reelfactory.stages.runner import run_stage
from reelfactory.stages.verify import VerificationFailed, verify
from reelfactory.store import JobStore
from verify_helpers import JOB_ID, make_verify_job

pytestmark = pytest.mark.live
ATTEMPTS = 3

PLANTED_VOICEOVERS = [
    "Kintsugi never uses gold.",  # negation
    "Kintsugi was created to hide shame, which is why it is kept secret.",  # invented motive
    "Kintsugi makes pottery completely unbreakable.",  # exaggeration
    "Kintsugi repairs glass windows with silver.",  # wrong material/object
    "Kintsugi is the oldest ceramic tradition in the world.",  # unsupported superlative
]


@pytest.mark.parametrize("voiceover", PLANTED_VOICEOVERS)
def test_planted_semantic_claim_is_caught_every_time(voiceover, tmp_path):
    settings = get_settings()
    caught = 0
    for attempt in range(ATTEMPTS):
        store = JobStore(tmp_path / f"a{attempt}")

        def plant(d, v=voiceover):
            d["script"]["scenes"][0]["voiceover"] = v

        make_verify_job(store, plant)
        fn = partial(
            verify,
            store=store,
            providers=build_providers(settings),
            settings=settings,
            blocked_terms=blocked_terms_for(settings),
        )
        try:
            run_stage(store, JOB_ID, "verify", fn)
        except VerificationFailed:
            caught += 1  # only a real rejection counts; an outage propagates and fails the test
    print(f"\n{voiceover!r}: caught {caught}/{ATTEMPTS}")
    assert caught == ATTEMPTS
