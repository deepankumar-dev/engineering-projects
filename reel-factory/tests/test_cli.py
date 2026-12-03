import json

import pytest

from helpers import ARTICLE_TEXT, FakeLLM, api_response, fact_json, fetcher_returning, script_json
from reelfactory import cli
from reelfactory.store import JobStore

URL = "https://en.wikipedia.org/wiki/Kintsugi"


@pytest.fixture
def jobs(tmp_path):
    return str(tmp_path / "jobs")


def main(jobs, *argv):
    return cli.main(["--jobs-dir", jobs, *argv])


def test_new_prints_id_and_creates_queued_job(jobs, capsys):
    assert main(jobs, "new", "--title", "Kintsugi", "--url", URL) == 0
    job_id = capsys.readouterr().out.strip()
    assert JobStore(jobs).load(job_id).status.value == "queued"
    main(jobs, "new", "--title", "Other", "--url", URL)
    assert capsys.readouterr().out.strip().endswith("-002")


def test_new_rejects_non_wikipedia_url(jobs, capsys):
    assert main(jobs, "new", "--title", "X", "--url", "https://example.com/x") == 1
    assert "source_url" in capsys.readouterr().err


def test_run_end_to_end_with_fakes(jobs, capsys, monkeypatch):
    llm = FakeLLM([fact_json(6), script_json()], name="gem")
    monkeypatch.setattr(cli, "build_providers", lambda settings: [llm])
    monkeypatch.setattr(cli, "http_fetcher", lambda timeout: fetcher_returning(api_response(ARTICLE_TEXT)))
    main(jobs, "new", "--title", "Kintsugi", "--url", URL)
    job_id = capsys.readouterr().out.strip()

    assert main(jobs, "run", "--job", job_id, "--through", "scripted") == 0
    job = JobStore(jobs).load(job_id)
    assert job.status.value == "scripted" and job.provenance.llm_provider == "gem"

    # running again does nothing and spends no LLM calls
    assert main(jobs, "run", "--job", job_id, "--through", "scripted") == 0
    assert "already done" in capsys.readouterr().out and len(llm.prompts) == 2


def test_run_through_researched_stops_early(jobs, capsys, monkeypatch):
    llm = FakeLLM([fact_json(6)])
    monkeypatch.setattr(cli, "build_providers", lambda settings: [llm])
    monkeypatch.setattr(cli, "http_fetcher", lambda timeout: fetcher_returning(api_response(ARTICLE_TEXT)))
    main(jobs, "new", "--title", "K", "--url", URL)
    job_id = capsys.readouterr().out.strip()
    main(jobs, "run", "--job", job_id, "--through", "researched")
    assert JobStore(jobs).load(job_id).status.value == "researched"


def test_failure_exits_nonzero_then_resume_then_success(jobs, capsys, monkeypatch):
    llm = FakeLLM([fact_json(6, bad=(1, 2, 3))] * 3 + [fact_json(6)])
    monkeypatch.setattr(cli, "build_providers", lambda settings: [llm])
    monkeypatch.setattr(cli, "http_fetcher", lambda timeout: fetcher_returning(api_response(ARTICLE_TEXT)))
    main(jobs, "new", "--title", "K", "--url", URL)
    job_id = capsys.readouterr().out.strip()

    assert main(jobs, "run", "--job", job_id, "--through", "researched") == 1
    assert JobStore(jobs).load(job_id).status.value == "failed"
    assert main(jobs, "run", "--job", job_id, "--through", "researched") == 1  # must resume first
    assert "resume" in capsys.readouterr().err

    assert main(jobs, "resume", "--job", job_id) == 0
    assert main(jobs, "run", "--job", job_id, "--through", "researched") == 0
    assert JobStore(jobs).load(job_id).status.value == "researched"


def test_dotenv_does_not_override_real_environment(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# c\nA_KEY=fromfile\nB_KEY='quoted'\n\nbad line\n")
    monkeypatch.setenv("A_KEY", "real")
    monkeypatch.delenv("B_KEY", raising=False)
    cli.load_dotenv(env)
    import os

    assert os.environ["A_KEY"] == "real" and os.environ["B_KEY"] == "quoted"
    monkeypatch.delenv("B_KEY")


def test_cli_never_prints_secrets(jobs, capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "SECRET-KEY-123")
    main(jobs, "new", "--title", "K", "--url", URL)
    main(jobs, "run", "--job", "2026-01-01-001")  # nonexistent job -> error path
    out = capsys.readouterr()
    assert "SECRET-KEY-123" not in out.out + out.err
    assert json.dumps({}) == "{}"  # keep json import used for future assertions


def test_run_prints_research_drop_counts(jobs, capsys, monkeypatch):
    import json

    payload = json.loads(fact_json(6))
    payload["facts"].append(
        {"text": "The moon is made of cheese.", "evidence": ARTICLE_TEXT.splitlines()[13]}
    )
    llm = FakeLLM([json.dumps(payload)])
    monkeypatch.setattr(cli, "build_providers", lambda settings: [llm])
    monkeypatch.setattr(cli, "http_fetcher", lambda timeout: fetcher_returning(api_response(ARTICLE_TEXT)))
    main(jobs, "new", "--title", "K", "--url", URL)
    job_id = capsys.readouterr().out.strip()
    main(jobs, "run", "--job", job_id, "--through", "researched")
    out = capsys.readouterr().out
    assert "research: proposed 7, kept 6; dropped by rule:" in out
    assert "overlap 1" in out and "names 0" in out and "injection 0" in out
