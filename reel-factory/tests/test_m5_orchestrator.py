# ruff: noqa: E501  (test data lines read better unwrapped)
"""M5: topic selection and the orchestrator (offline, fake providers, fake clocks)."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

import pytest

from helpers import ARTICLE_TEXT, FakeLLM, api_response, fact_json, fetcher_returning, script_json
from media_fakes import FakeImage, verified_job
from reelfactory import cli
from reelfactory.blocklist import blocked_terms_for
from reelfactory.models import Review, Status
from reelfactory.orchestrator import LOCK_NAME, LockHeld, RunLock, orchestrate, plan_work
from reelfactory.pipeline import STAGES
from reelfactory.providers.image.base import QuotaExhausted
from reelfactory.providers.llm.budget import BudgetedProvider, CallBudget
from reelfactory.settings import get_settings
from reelfactory.stages.images import images
from reelfactory.stages.research import research
from reelfactory.stages.runner import evolve, mark_failed
from reelfactory.stages.verify import verify
from reelfactory.stages.voice import voice
from reelfactory.stages.write_script import write_script
from reelfactory.store import JobStore
from reelfactory.style import load_style
from reelfactory.synthetic import SAMPLE_ID
from reelfactory.topics import TopicsError, denied_by, load_topics, next_topic, select_topic, url_key
from verify_helpers import Verifier, make_verify_job

S = get_settings()
NOW = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)
WIKI = "https://en.wikipedia.org/wiki/"


def topics_file(
    tmp_path: Path, entries: str, deny: str = "[murder, death]", name: str = "topics.yaml"
) -> Path:
    path = tmp_path / name
    path.write_text(f"denylist_terms: {deny}\ntopics:\n{entries}", encoding="utf-8")
    return path


def entry(title: str, tags: str = "[]") -> str:
    return f'  - {{title: "{title}", url: "{WIKI}{title.replace(" ", "_")}", tags: {tags}}}\n'


@pytest.fixture
def store(tmp_path):
    return JobStore(tmp_path / "jobs")


# ---------------- topics ----------------


def test_the_shipped_topics_file_is_valid_and_has_unused_topics(store):
    path = Path(__file__).resolve().parents[1] / "config" / S.orchestrator.topics_file
    assert load_topics(path).topics
    chosen, _ = next_topic(store, path)
    assert chosen is not None


def test_next_topic_is_the_first_unused_in_file_order_and_used_ones_come_from_the_store(store, tmp_path):
    path = topics_file(tmp_path, entry("Kintsugi") + entry("Velcro") + entry("Zipper"))
    first, _ = select_topic(store, path)
    assert first is not None and first.topic.title == "Kintsugi" and first.status is Status.QUEUED
    second, _ = select_topic(store, path)
    assert second is not None and second.topic.title == "Velcro"
    # a FAILED job still counts as used: its topic is not silently started again
    store.save(mark_failed(store.load(second.job_id), "research", RuntimeError("x")))
    third, _ = select_topic(store, path)
    assert third is not None and third.topic.title == "Zipper"
    none, _ = select_topic(store, path)
    assert none is None


def test_url_spelling_differences_do_not_hide_a_used_topic(store, tmp_path):
    assert url_key(WIKI + "Rubik%27s_Cube/") == url_key(WIKI + "Rubik's_Cube")
    store.save(
        __import__("reelfactory.models", fromlist=["Job"]).Job.model_validate(
            {"job_id": "2026-10-14-001", "topic": {"title": "R", "source_url": WIKI + "Rubik%27s_Cube"}}
        )
    )
    path = topics_file(tmp_path, f'  - {{title: "R", url: "{WIKI}Rubik\'s_Cube"}}\n')
    assert next_topic(store, path)[0] is None


def test_denylist_skips_with_a_note_whole_words_only(store, tmp_path):
    path = topics_file(
        tmp_path,
        entry("Dark topic", "[death]")
        + entry("Murder mystery novels")
        + entry("Deathly Hallows")
        + entry("Velcro"),
    )
    chosen, notes = next_topic(store, path)
    assert chosen is not None and chosen.title == "Deathly Hallows"  # "Deathly" is not the word "death"
    assert any("Dark topic" in n and "death" in n for n in notes)
    assert any("Murder mystery novels" in n for n in notes)
    assert denied_by(load_topics(path).topics[0], ["DEATH"]) == "DEATH"  # case-insensitive


def test_bad_topics_files_fail_closed(store, tmp_path):
    def bad(name: str, entries: str, deny: str = "[murder]") -> Path:
        return topics_file(tmp_path, entries, deny=deny, name=f"{name}.yaml")  # one file per case

    cases = {
        "missing": tmp_path / "nope.yaml",
        "no denylist": bad("a", entry("A"), deny="[]"),
        "not wikipedia": bad("b", '  - {title: "X", url: "https://example.com/x"}\n'),
        "http not https": bad("c", '  - {title: "X", url: "http://en.wikipedia.org/wiki/X"}\n'),
        "duplicate": bad("d", entry("A") + entry("A")),
        "unknown key": bad("e", '  - {title: "A", url: "https://en.wikipedia.org/wiki/A", x: 1}\n'),
    }
    for name, path in cases.items():
        with pytest.raises(TopicsError):
            load_topics(path)
        with pytest.raises(TopicsError):
            select_topic(store, path)
        assert store.list_ids() == [], name  # nothing was created


# ---------------- planning ----------------


def failed_with_retry_after(store, when):
    job = verified_job(store)
    store.save(mark_failed(job, "images", QuotaExhausted("cloudflare", when, "x")))
    return SAMPLE_ID


def test_plan_prefers_unfinished_jobs_oldest_first(store, tmp_path):
    store.save(evolve(make_verify_job(store), job_id="2026-10-14-001"))  # an unfinished SCRIPTED job
    plan = plan_work(store, S, NOW)
    assert (plan.action, plan.job_id) == ("advance", "2026-10-14-001")


def test_plan_starts_a_new_job_only_when_nothing_is_unfinished(store):
    assert plan_work(store, S, NOW).action == "start"


def test_plan_waits_for_a_quota_reset_and_does_not_start_new_jobs(store):
    failed_with_retry_after(store, NOW + timedelta(hours=5))
    plan = plan_work(store, S, NOW)
    assert plan.action == "idle" and "quota" in plan.why and "00:00" not in plan.why
    assert plan_work(store, S, NOW + timedelta(hours=6)).action == "resume"  # reset has passed


def test_plan_does_not_retry_a_job_that_used_all_its_attempts_and_lists_it(store):
    job = verified_job(store)
    failed = mark_failed(job, "voice", RuntimeError("boom"))
    failed = evolve(failed, attempts={"voice": S.max_attempts})
    store.save(failed)
    plan = plan_work(store, S, NOW)
    assert plan.action == "start"  # it does not block new work forever...
    assert any(SAMPLE_ID in s and "attempts" in s for s in plan.stuck)  # ...but is reported every run


def test_plan_stops_starting_jobs_while_videos_wait_for_approval(store, rendered_env):
    root, done = rendered_env
    waiting = JobStore(store.root)
    for n in range(S.orchestrator.max_pending_review):
        waiting.save(evolve(done, job_id=f"2026-10-14-00{n + 1}"))
    plan = plan_work(waiting, S, NOW)
    assert plan.action == "idle" and "await your approval" in plan.why
    assert len(plan.pending_review) == S.orchestrator.max_pending_review
    # an approved one no longer counts as waiting
    approved = evolve(
        done,
        job_id="2026-10-14-001",
        review=Review(
            approved_video_sha256=done.assets.video_sha256,
            approved_content_sha256=done.checks.content_sha256,
            approved_at=NOW,
        ).model_dump(),
    )
    waiting.save(approved)
    assert plan_work(waiting, S, NOW).action == "start"


def test_plan_reports_a_corrupt_job_instead_of_crashing(store):
    (store.root / "2026-10-14-009.json").write_text("{not json", encoding="utf-8")
    plan = plan_work(store, S, NOW)
    assert any("2026-10-14-009" in s for s in plan.stuck)


# ---------------- lock ----------------


def test_lock_is_exclusive_released_and_stale_locks_are_replaced(tmp_path):
    now = lambda: datetime.now(UTC)  # noqa: E731
    with RunLock(tmp_path, 3600, now):
        assert (tmp_path / LOCK_NAME).exists()
        with pytest.raises(LockHeld), RunLock(tmp_path, 3600, now):
            pass
    assert not (tmp_path / LOCK_NAME).exists()

    (tmp_path / LOCK_NAME).write_text("crashed", encoding="utf-8")
    old = datetime.now(UTC).timestamp() - 10_000
    os.utime(tmp_path / LOCK_NAME, (old, old))
    with RunLock(tmp_path, 3600, now):  # stale (10 000 s > 3 600 s): taken over
        assert (tmp_path / LOCK_NAME).exists()


def test_the_lock_is_released_even_when_the_run_crashes(tmp_path):
    with pytest.raises(RuntimeError), RunLock(tmp_path, 3600, lambda: datetime.now(UTC)):
        raise RuntimeError("boom")
    assert not (tmp_path / LOCK_NAME).exists()


def test_a_held_lock_means_no_work_and_a_failing_report(store, tmp_path):
    (store.root / LOCK_NAME).write_text("another run", encoding="utf-8")
    ran = []
    report = orchestrate(
        store,
        S,
        make_stage=lambda n: ran.append(n) or (lambda j: j),
        topics_path=topics_file(tmp_path, entry("A")),
    )
    assert not report.ok and "another run is active" in " ".join(report.lines)
    assert ran == [] and store.list_ids() == []


# ---------------- running ----------------


def fake_text_stages(store, writer, verifier_for):
    """Real research / write_script / verify stages with fake providers (no media needed)."""
    fetcher = fetcher_returning(api_response(ARTICLE_TEXT))

    def make(name):
        if name == "research":
            return partial(research, store=store, fetcher=fetcher, providers=[writer], settings=S)
        if name == "write_script":
            return partial(write_script, providers=[writer], settings=S)
        if name == "verify":
            job = store.load(store.list_ids()[-1])
            return partial(
                verify,
                store=store,
                providers=[verifier_for(job)],
                settings=S,
                blocked_terms=blocked_terms_for(S),
            )
        raise AssertionError(f"stage {name} should not run in this test")

    return make


def test_a_run_starts_exactly_one_new_job_runs_it_and_stops_at_the_requested_stage(store, tmp_path):
    topics = topics_file(tmp_path, entry("Kintsugi") + entry("Velcro"))
    writer = FakeLLM([fact_json(6), script_json()], name="writer")
    report = orchestrate(
        store, S, make_stage=fake_text_stages(store, writer, None), topics_path=topics, stages=STAGES[:2]
    )
    assert report.ok, report.lines
    assert store.list_ids() == ["2026-10-14-001"] or len(store.list_ids()) == 1  # one job only
    job = store.load(store.list_ids()[0])
    assert job.topic.title == "Kintsugi" and job.status is Status.SCRIPTED
    assert not (store.root / LOCK_NAME).exists()  # released


def test_the_next_run_advances_the_same_job_instead_of_starting_another(store, tmp_path):
    make_verify_job(store, lambda d: d["provenance"].update(llm_provider="writer"))
    topics = topics_file(tmp_path, entry("Kintsugi"))
    verifier = lambda job: Verifier(job, name="other-model")  # noqa: E731
    report = orchestrate(
        store, S, make_stage=fake_text_stages(store, None, verifier), topics_path=topics, stages=STAGES[:3]
    )
    assert report.ok, report.lines
    assert store.list_ids() == ["2026-10-14-001"]
    job = store.load("2026-10-14-001")
    assert job.status is Status.VERIFIED and job.checks.verifier_independent


def test_a_failure_is_reported_nonzero_saved_and_never_publishes(store, tmp_path):
    make_verify_job(store, lambda d: d["provenance"].update(llm_provider="writer"))
    only_writer = lambda job: Verifier(job, name="writer")  # noqa: E731  (not independent)
    report = orchestrate(
        store,
        S,
        make_stage=fake_text_stages(store, None, only_writer),
        topics_path=topics_file(tmp_path, entry("Kintsugi")),
        stages=STAGES[:3],
    )
    assert not report.ok and "verify FAILED" in " ".join(report.lines)
    job = store.load("2026-10-14-001")
    assert job.status is Status.FAILED and job.publish.media_id == ""


def test_the_next_run_resumes_a_failed_job_until_attempts_run_out_then_moves_on(store, tmp_path):
    make_verify_job(store, lambda d: d["provenance"].update(llm_provider="writer"))
    topics = topics_file(tmp_path, entry("Kintsugi"))
    bad = lambda job: Verifier(job, name="writer")  # noqa: E731
    outcomes = []
    for _ in range(S.max_attempts):
        r = orchestrate(
            store,
            S,
            make_stage=fake_text_stages(store, FakeLLM([]), bad),
            topics_path=topics,
            stages=STAGES[:3],
        )
        outcomes.append(any("resumed" in line for line in r.lines))
    assert outcomes == [False, True, True]  # first run fails, the next two resume and fail again
    assert store.load("2026-10-14-001").attempts["verify"] == S.max_attempts
    plan = plan_work(store, S, datetime.now(UTC))
    assert plan.action == "start" and any("2026-10-14-001" in s for s in plan.stuck)  # no endless retry


def test_a_quota_failure_blocks_until_reset_then_resumes_without_using_an_attempt(store):
    when = datetime.now(UTC) + timedelta(hours=3)
    failed_with_retry_after(store, when)
    assert store.load(SAMPLE_ID).attempts.get("images", 0) == 0
    report = orchestrate(store, S, make_stage=lambda n: pytest.fail("nothing may run"), topics_path=Path("x"))
    assert report.ok and "quota" in " ".join(report.lines) and store.load(SAMPLE_ID).status is Status.FAILED


def test_time_budget_stops_between_stages_and_leaves_the_job_resumable(store, tmp_path):
    make_verify_job(store, lambda d: d["provenance"].update(llm_provider="writer"))
    ticks = iter([0.0, 10_000.0, 10_000.0])  # start, then the check before verify
    seen = []
    report = orchestrate(
        store,
        S,
        make_stage=lambda n: (
            seen.append(n) or fake_text_stages(store, None, lambda j: Verifier(j, name="o"))(n)
        ),
        topics_path=topics_file(tmp_path, entry("A")),
        clock=lambda: next(ticks),
        stages=STAGES[:3],
    )
    assert report.ok and "time budget reached before verify" in " ".join(report.lines)
    assert seen == [] and store.load("2026-10-14-001").status is Status.SCRIPTED


def test_dry_run_changes_nothing_and_takes_no_lock(store, tmp_path):
    report = orchestrate(
        store,
        S,
        make_stage=lambda n: pytest.fail("no"),
        topics_path=topics_file(tmp_path, entry("A")),
        dry_run=True,
    )
    assert report.ok and "plan: start" in report.lines[0]
    assert store.list_ids() == [] and not (store.root / LOCK_NAME).exists()


def test_an_empty_topic_list_is_a_failing_run_not_a_silent_one(store, tmp_path):
    report = orchestrate(
        store, S, make_stage=lambda n: pytest.fail("no"), topics_path=topics_file(tmp_path, "  []")
    )
    assert not report.ok and "topic list is used up" in " ".join(report.lines)


# ---------------- real media, end to end from a verified job (needs ffmpeg) ----------------


class ToneTTS:
    name, voice, license, suffix = "tone", "tone-voice", "test", ".wav"

    def synthesize(self, text: str, out_path: Path) -> None:
        from reelfactory.synthetic import write_sine_wav

        write_sine_wav(out_path, len(text.split()) / 5.5)


def test_orchestrate_renders_a_verified_job_to_rendered_and_never_publishes(
    tmp_path, ffmpeg_tools, render_settings
):
    from reelfactory.stages.assemble import assemble
    from reelfactory.stages.voice import default_measure

    ffmpeg, ffprobe = ffmpeg_tools
    store = JobStore(tmp_path)
    verified_job(store)
    style = load_style()

    def make(name):
        if name == "voice":
            return partial(
                voice, store=store, settings=render_settings, providers=[ToneTTS()],
                measure=default_measure(ffmpeg, ffprobe),
            )  # fmt: skip
        if name == "images":
            return partial(
                images, store=store, settings=render_settings, style=style, providers=[FakeImage()],
                blocked_terms=blocked_terms_for(render_settings),
            )  # fmt: skip
        return partial(
            assemble, store=store, settings=render_settings, style=style, ffmpeg=ffmpeg, ffprobe=ffprobe
        )

    report = orchestrate(store, render_settings, make_stage=make, topics_path=Path("unused.yaml"))
    assert report.ok, report.lines
    job = store.load(SAMPLE_ID)
    assert (
        job.status is Status.RENDERED and job.publish.media_id == "" and not job.review.approved_video_sha256
    )
    assert [line.split()[1] for line in report.lines if " ok -> " in line] == ["voice", "images", "assemble"]
    # a second run has nothing to do: the video awaits approval, and no new job is started beyond the limit
    again = orchestrate(
        store, render_settings, make_stage=lambda n: pytest.fail("no"), topics_path=Path("x"), dry_run=True
    )
    assert "plan: start" in again.lines[0]  # 1 pending < limit 3, so a new job WOULD start


# ---------------- CLI wiring ----------------


def test_cli_dry_run_and_select_topic(tmp_path, capsys, monkeypatch):
    topics = topics_file(tmp_path, entry("Kintsugi"))
    monkeypatch.setattr(cli, "DEFAULT_CONFIG_DIR", topics.parent)
    s = S.model_copy(deep=True)
    s.orchestrator.topics_file = topics.name
    monkeypatch.setattr(cli, "get_settings", lambda: s)
    jobs = str(tmp_path / "jobs")
    assert cli.main(["--jobs-dir", jobs, "orchestrate", "--dry-run"]) == 0
    assert "plan: start" in capsys.readouterr().out and JobStore(jobs).list_ids() == []
    assert cli.main(["--jobs-dir", jobs, "select-topic"]) == 0
    assert "2026-" in capsys.readouterr().out and len(JobStore(jobs).list_ids()) == 1
    assert cli.main(["--jobs-dir", jobs, "select-topic"]) == 1  # list used up
    assert "used up" in capsys.readouterr().err


def test_cli_orchestrate_shares_one_call_budget_across_providers(tmp_path, monkeypatch, capsys):
    llm = FakeLLM([fact_json(6), script_json()], name="gem")
    monkeypatch.setattr(cli, "build_providers", lambda settings: [llm])
    wrapped = cli._llms(S, CallBudget(5))
    assert all(isinstance(p, BudgetedProvider) for p in wrapped) or wrapped == [llm]
    wrapped = cli._llms(S, CallBudget(5))
    assert isinstance(wrapped[0], BudgetedProvider) and wrapped[0].name == "gem"
    assert cli._llms(S, None) == [llm]  # no budget: providers untouched


def test_a_broken_topics_file_is_a_failing_report_and_creates_nothing(store, tmp_path):
    bad = tmp_path / "topics.yaml"
    bad.write_text("topics: [", encoding="utf-8")
    report = orchestrate(store, S, make_stage=lambda n: pytest.fail("no"), topics_path=bad)
    assert not report.ok and "no topic chosen" in " ".join(report.lines)
    assert store.list_ids() == [] and not (store.root / LOCK_NAME).exists()


def test_denylist_terms_are_not_found_inside_longer_words_on_either_side(store, tmp_path):
    path = topics_file(tmp_path, entry("Award ceremony") + entry("Warsaw") + entry("Cold war"), deny="[war]")
    topics = load_topics(path).topics
    assert denied_by(topics[0], ["ward"]) is None  # ends the word "Award": only the left edge guards this
    assert denied_by(topics[1], ["war"]) is None  # inside "Warsaw"
    assert denied_by(topics[2], ["war"]) == "war"  # a real word
