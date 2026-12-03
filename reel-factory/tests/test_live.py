"""Real network + real LLM. Skipped by default; run with: pytest -m live

Needs GEMINI_API_KEY and WIKI_CONTACT. Each topic costs a few free-tier LLM calls.
"""

import pytest

from reelfactory import cli
from reelfactory.models import Status
from reelfactory.store import JobStore

TOPICS = ["Kintsugi", "Rosetta_Stone", "Toy_Story", "Great_Wall_of_China", "Monopoly_(game)"]

pytestmark = pytest.mark.live


@pytest.mark.parametrize("slug", TOPICS)
def test_topic_becomes_valid_scripted_job(slug, tmp_path, capsys):
    jobs = str(tmp_path)
    url = f"https://en.wikipedia.org/wiki/{slug}"
    assert cli.main(["--jobs-dir", jobs, "new", "--title", slug.replace("_", " "), "--url", url]) == 0
    job_id = capsys.readouterr().out.strip()
    assert cli.main(["--jobs-dir", jobs, "run", "--job", job_id, "--through", "scripted"]) == 0
    job = JobStore(jobs).load(job_id)  # load() re-validates the whole record
    assert job.status is Status.SCRIPTED
    source = JobStore(jobs).load_source(job)
    assert all(f.evidence.split()[0] in source for f in job.facts)
