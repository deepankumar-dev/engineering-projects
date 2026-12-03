"""CLI entry point: explain.py /path/to/project --depth simple|intermediate|deep"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from explainer.curriculum import LESSONS, get_lesson, list_topics_by_track
from explainer.narrator import DEFAULT_MODEL, narrate
from explainer.profile_builder import build_profile
from explainer.tutor import export_curriculum, run_curriculum_interactive, run_lesson_interactive

LEARN_ALL = "__all__"


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="explain",
        description="Scan a local Python and/or JavaScript/TypeScript project and produce a layered "
                     "architecture explanation, fully offline. Also includes a from-scratch Python "
                     "tutor mode (--learn).",
    )
    parser.add_argument(
        "project_path",
        nargs="?",
        help="Path to the project to analyze. Not needed with --learn or --export-curriculum.",
    )
    parser.add_argument(
        "--depth",
        choices=["simple", "intermediate", "deep"],
        default="intermediate",
        help="Explanation depth (default: intermediate)",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Ollama model to use for narration/tutoring (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--no-narration",
        action="store_true",
        help="Skip the LLM narration step; only print the structured profile.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full structured architecture profile as JSON.",
    )
    parser.add_argument(
        "--export",
        metavar="FILE.md",
        help="Write the narrated explanation to a Markdown file.",
    )
    parser.add_argument(
        "--learn",
        nargs="?",
        const=LEARN_ALL,
        metavar="TOPIC",
        help="Run the interactive Python tutor. With no TOPIC, walks the full "
             "curriculum in order; with a TOPIC id (see --list-topics), runs "
             "just that lesson. No project path needed.",
    )
    parser.add_argument(
        "--list-topics",
        action="store_true",
        help="List available tutor topic ids and exit.",
    )
    parser.add_argument(
        "--export-curriculum",
        metavar="DIR",
        help="Write the full Python curriculum as Markdown lesson files into DIR and exit.",
    )
    return parser


def _print_summary(profile) -> None:
    data = profile.as_dict()
    summary = data["summary"]
    fp = data["fingerprint"]

    print(f"Project: {data['root']}")
    print(f"Language: {fp['language']}")
    print(
        f"Source files: {summary['file_count']} "
        f"({summary['python_file_count']} Python, {summary['js_file_count']} JS/TS)  |  "
        f"Total lines: {summary['total_lines']}"
    )
    print(f"Entry points: {', '.join(summary['entry_points']) or 'none detected'}")
    if summary["infra_files"]:
        print(f"Infra/config files: {', '.join(summary['infra_files'])}")

    if fp["libraries"]:
        print("Detected stack:")
        for name, category in sorted(fp["libraries"].items()):
            print(f"  - {name}: {category}")
    else:
        print("Detected stack: stdlib-only or no recognized libraries")

    print("\nRoles:")
    for role in data["roles"]:
        flag = "  [MISMATCH]" if role["mismatch"] else ""
        print(f"  {role['path']:<50} {role['role']:<12} ({role['confidence']}){flag}")

    if data["mismatches"]:
        print("\nFlagged mismatches:")
        for m in data["mismatches"]:
            print(f"  - {m['path']}: {'; '.join(m['notes'])}")


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    if args.list_topics:
        track_labels = {"fundamentals": "Fundamentals", "dsa": "Data Structures & Algorithms (LeetCode prep)"}
        for track, topics in list_topics_by_track():
            print(f"\n{track_labels.get(track, track)}:")
            for topic_id, title in topics:
                print(f"  {topic_id:<22} {title}")
        return 0

    if args.export_curriculum:
        written = export_curriculum(args.export_curriculum)
        print(f"Wrote {len(written)} files to {args.export_curriculum}")
        return 0

    if args.learn:
        if args.learn == LEARN_ALL:
            run_curriculum_interactive(list(LESSONS), model=args.model)
            return 0
        lesson = get_lesson(args.learn)
        if lesson is None:
            print(f"Error: unknown topic '{args.learn}'. Run --list-topics to see options.", file=sys.stderr)
            return 1
        run_lesson_interactive(lesson, model=args.model)
        return 0

    if not args.project_path:
        parser.error("project_path is required unless using --learn, --list-topics, or --export-curriculum")

    project_path = Path(args.project_path)
    if not project_path.exists():
        print(f"Error: path does not exist: {project_path}", file=sys.stderr)
        return 1

    try:
        profile = build_profile(project_path)
    except NotADirectoryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not profile.scan.python_files and not profile.scan.js_files:
        print(f"No Python or JavaScript/TypeScript files found under {project_path}", file=sys.stderr)
        return 1

    if args.json:
        print(profile.to_json())
        return 0

    _print_summary(profile)

    if args.no_narration:
        return 0

    print(f"\nGenerating '{args.depth}' explanation with {args.model}...\n")
    try:
        explanation = narrate(profile, depth=args.depth, model=args.model)
    except RuntimeError as exc:
        print(f"\n[narration unavailable] {exc}", file=sys.stderr)
        return 2

    print("=" * 70)
    print(explanation)
    print("=" * 70)

    if args.export:
        export_path = Path(args.export)
        export_path.write_text(
            f"# Architecture Explanation ({args.depth})\n\n"
            f"Project: `{profile.root}`\n\n"
            f"{explanation}\n",
            encoding="utf-8",
        )
        print(f"\nExported to {export_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
