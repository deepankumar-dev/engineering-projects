"""Command line: create a job from a topic you choose, then run stages on it.

    python -m reelfactory new --title "Kintsugi" --url https://en.wikipedia.org/wiki/Kintsugi
    python -m reelfactory run --job 2026-10-14-001 --through verified
    python -m reelfactory resume --job 2026-10-14-001

Secrets come from environment variables (GEMINI_API_KEY) and WIKI_CONTACT is
the User-Agent contact Wikimedia requires. A local .env file is read if present.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from reelfactory import assets_manifest, media
from reelfactory.blocklist import blocked_terms_for
from reelfactory.models import Job, Review, Status, rerender, resume
from reelfactory.orchestrator import orchestrate
from reelfactory.pipeline import STAGES, already_done
from reelfactory.providers.image import build_image_providers
from reelfactory.providers.llm import build_providers
from reelfactory.providers.llm.base import LLMProvider
from reelfactory.providers.llm.budget import BudgetedProvider, CallBudget
from reelfactory.providers.tts import build_tts_providers
from reelfactory.settings import DEFAULT_PATH, Settings, get_settings
from reelfactory.stages.assemble import assemble
from reelfactory.stages.images import images
from reelfactory.stages.research import research
from reelfactory.stages.runner import StageFn, evolve, run_stage
from reelfactory.stages.verify import verify
from reelfactory.stages.voice import voice
from reelfactory.stages.write_script import write_script
from reelfactory.store import JobStore
from reelfactory.style import load_style
from reelfactory.synthetic import build_sample_job
from reelfactory.topics import select_topic
from reelfactory.wikipedia import http_fetcher

DEFAULT_CONFIG_DIR = DEFAULT_PATH.parent


def load_dotenv(path: Path = Path(".env")) -> None:
    """Minimal KEY=VALUE loader. Real environment variables win over the file."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def cmd_new(store: JobStore, args: argparse.Namespace) -> int:
    job = Job.model_validate(
        {"job_id": store.next_job_id(), "topic": {"title": args.title, "source_url": args.url}}
    )
    store.save(job)
    print(job.job_id)
    return 0


def format_research_stats(job: Job) -> str:
    s = job.research_stats
    return (
        f"research: proposed {s.proposed}, kept {s.kept}; dropped by rule: "
        f"evidence {s.dropped_evidence}, numbers {s.dropped_numbers}, injection {s.dropped_injection}, "
        f"names {s.dropped_names}, overlap {s.dropped_overlap}, negation {s.dropped_negation}, "
        f"quantifier {s.dropped_quantifier}"
    )


def _llms(settings: Settings, budget: CallBudget | None) -> list[LLMProvider]:
    chain = build_providers(settings)
    return chain if budget is None else [BudgetedProvider(p, budget) for p in chain]


def stage_fn(name: str, store: JobStore, settings: Settings, budget: CallBudget | None = None) -> StageFn:
    """Build one stage's function. Providers (and so their credentials) are built only when needed."""
    if name == "research":
        return partial(
            research,
            store=store,
            fetcher=http_fetcher(settings.llm.timeout_sec),
            providers=_llms(settings, budget),
            settings=settings,
        )
    if name == "write_script":
        return partial(write_script, providers=_llms(settings, budget), settings=settings)
    if name == "verify":
        return partial(
            verify,
            store=store,
            providers=_llms(settings, budget),
            settings=settings,
            blocked_terms=blocked_terms_for(settings),
        )
    if name == "voice":
        tts, tts_skipped = build_tts_providers(settings)
        return partial(voice, store=store, settings=settings, providers=tts, skipped=tts_skipped)
    if name == "images":
        pics, pics_skipped = build_image_providers(settings)
        return partial(
            images,
            store=store,
            settings=settings,
            style=load_style(),
            providers=pics,
            skipped=pics_skipped,
            blocked_terms=blocked_terms_for(settings),
        )
    return partial(assemble, store=store, settings=settings, style=load_style())


def _stage_detail(job: Job, name: str) -> str:
    p = job.provenance
    if name == "voice":
        return f"(voice: {p.tts_provider} / {p.tts_voice}; license: {p.tts_voice_license})"
    if name == "images":
        return f"(images: {p.image_provider})"
    return f"(llm: {p.llm_provider})"


def cmd_run(store: JobStore, args: argparse.Namespace) -> int:
    settings = get_settings()
    for name, through in STAGES:
        job = store.load(args.job)
        if already_done(job, name, through):
            print(f"{name}: already done ({job.status.value})")
        else:
            job = run_stage(store, args.job, name, stage_fn(name, store, settings))
            print(f"{name}: ok -> {job.status.value} {_stage_detail(job, name)}")
        if name == "research":
            print(format_research_stats(store.load(args.job)))
        if through == args.through:
            break
    return 0


def cmd_select_topic(store: JobStore, _args: argparse.Namespace) -> int:
    settings = get_settings()
    job, notes = select_topic(store, DEFAULT_CONFIG_DIR / settings.orchestrator.topics_file)
    for n in notes:
        print(n)
    if job is None:
        print("the topic list is used up (or every remaining entry is denied): add topics", file=sys.stderr)
        return 1
    print(job.job_id)
    print(f"  {job.topic.title} <{job.topic.source_url}>")
    return 0


def cmd_orchestrate(store: JobStore, args: argparse.Namespace) -> int:
    settings = get_settings()
    budget = CallBudget(settings.orchestrator.max_llm_calls)
    report = orchestrate(
        store,
        settings,
        make_stage=lambda name: stage_fn(name, store, settings, budget),
        topics_path=DEFAULT_CONFIG_DIR / settings.orchestrator.topics_file,
        dry_run=args.dry_run,
    )
    for line in report.lines:
        print(line)
    print(f"LLM calls used: {budget.used}/{budget.max_calls}")
    return 0 if report.ok else 1


def cmd_approve(store: JobStore, args: argparse.Namespace) -> int:
    """Record that a human watched THIS video. Binds the file's hash and the verified content digest,
    so re-rendering or editing anything makes the approval void. M6's publish requires it."""
    job = store.load(args.job)
    if job.status is not Status.RENDERED:
        raise RuntimeError(f"only a rendered job can be approved, job is {job.status.value!r}")
    video = store.asset_path(job.job_id, job.assets.video)
    actual = media.sha256_file(video)
    if actual != job.assets.video_sha256:
        raise RuntimeError("the video file changed since it was rendered; render again before approving")
    review = Review(
        approved_video_sha256=actual,
        approved_content_sha256=job.checks.content_sha256,
        approved_at=datetime.now(UTC),
    )
    store.save(evolve(job, review=review.model_dump()))
    print(f"approved {job.job_id}")
    print(f"  video:  {video}")
    print(f"  sha256: {actual[:16]}... (any re-render voids this approval)")
    return 0


def cmd_regen_scene(store: JobStore, args: argparse.Namespace) -> int:
    job = rerender(store.load(args.job), scene=args.scene)
    store.save(job)
    print(
        f"{job.job_id}: scene {args.scene} will get a new picture "
        f"(variant {job.image_variants[args.scene]}). Run images, voice and assemble again; "
        "the other scenes' pictures are reused, so only this one spends image quota."
    )
    return 0


def cmd_assets(_store: JobStore, args: argparse.Namespace) -> int:
    if args.assets_command == "check":
        problems = assets_manifest.check_manifest()
        for p in problems:
            print(f"problem: {p}")
        print("assets: OK" if not problems else f"assets: {len(problems)} problem(s)")
        return 1 if problems else 0
    entry = assets_manifest.add_entry(
        Path(args.file),
        source=args.source,
        license_file=args.license_file,
        license_note=args.license_note,
        required=not args.optional,
    )
    print(f"recorded {entry.path} sha256 {entry.sha256[:16]}...")
    return 0


def cmd_sample(_store: JobStore, args: argparse.Namespace) -> int:
    """Render a synthetic video (gradient pictures + tones) through the real assemble stage."""
    out = Path(args.out)
    work = JobStore(out.parent / "_sample_work")
    job = build_sample_job(work)
    done = assemble(job, store=work, settings=get_settings(), style=load_style())
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(work.asset_path(done.job_id, done.assets.video), out)
    shutil.copyfile(work.asset_path(done.job_id, done.assets.preview_file), out.with_suffix(".preview.jpg"))
    probe = done.assets.video_probe
    assert probe is not None
    print(f"sample written: {out.resolve()}")
    print(f"preview sheet:  {out.with_suffix('.preview.jpg').resolve()}")
    print(
        f"  {probe.width}x{probe.height} {probe.fps:.0f}fps "
        f"{probe.video_codec}/{probe.audio_codec} {probe.duration_sec:.1f}s"
    )
    return 0


def cmd_resume(store: JobStore, args: argparse.Namespace) -> int:
    job = store.load(args.job)
    wait_until = job.errors[-1].retry_after if job.errors else None
    if wait_until is not None and datetime.now(UTC) < wait_until and not args.force:
        raise RuntimeError(
            f"{job.job_id}: the last failure was a daily quota; retrying before "
            f"{wait_until:%Y-%m-%d %H:%M} UTC cannot help (use --force to try anyway)"
        )
    job = resume(job, get_settings().max_attempts)
    store.save(job)
    print(f"{job.job_id}: resumed at {job.status.value}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="reelfactory")
    parser.add_argument("--jobs-dir", default="jobs", help="where job files live (default: ./jobs)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_new = sub.add_parser("new", help="create a queued job for a topic")
    p_new.add_argument("--title", required=True)
    p_new.add_argument("--url", required=True, help="https://en.wikipedia.org/wiki/<Title>")

    p_run = sub.add_parser("run", help="run stages on a job")
    p_run.add_argument("--job", required=True)
    p_run.add_argument("--through", choices=[t for _, t in STAGES], default="verified")

    p_resume = sub.add_parser("resume", help="reset a failed job to the stage it failed at")
    p_resume.add_argument("--job", required=True)
    p_resume.add_argument("--force", action="store_true", help="retry even before a recorded quota reset")

    sub.add_parser("select-topic", help="create a queued job for the next unused topic in config/topics.yaml")

    p_orch = sub.add_parser(
        "orchestrate", help="do one bounded unit of work (one job, through rendered); never publishes"
    )
    p_orch.add_argument("--dry-run", action="store_true", help="show what would be done; change nothing")

    p_approve = sub.add_parser("approve", help="approve the rendered video (after watching it)")
    p_approve.add_argument("--job", required=True)

    p_regen = sub.add_parser("regen-scene", help="get a new picture for one scene, then re-render")
    p_regen.add_argument("--job", required=True)
    p_regen.add_argument("--scene", type=int, required=True)

    p_assets = sub.add_parser("assets", help="check or extend assets/MANIFEST.json (fonts, voices)")
    assets_sub = p_assets.add_subparsers(dest="assets_command", required=True)
    assets_sub.add_parser(
        "check", help="verify every listed file's SHA-256 and that every font/voice is listed"
    )
    p_add = assets_sub.add_parser("add", help="hash a file you placed under assets/ and record it")
    p_add.add_argument("--file", required=True)
    p_add.add_argument("--source", required=True, help="where it came from (URL or description)")
    p_add.add_argument(
        "--license-file", default="", help="license text file under assets/ (relative to the project)"
    )
    p_add.add_argument("--license-note", default="", help="license string, when the license lives at a URL")
    p_add.add_argument("--optional", action="store_true", help="large file that is not committed")

    p_sample = sub.add_parser("sample", help="render a synthetic sample video (no network, no quota)")
    p_sample.add_argument("--out", default="output/sample.mp4")

    args = parser.parse_args(argv)
    store = JobStore(args.jobs_dir)
    handlers = {
        "new": cmd_new,
        "run": cmd_run,
        "resume": cmd_resume,
        "select-topic": cmd_select_topic,
        "orchestrate": cmd_orchestrate,
        "approve": cmd_approve,
        "regen-scene": cmd_regen_scene,
        "assets": cmd_assets,
        "sample": cmd_sample,
    }
    try:
        return handlers[args.command](store, args)
    except Exception as e:  # CLI boundary: show a clean message, non-zero exit
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
