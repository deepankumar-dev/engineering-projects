#!/usr/bin/env python3
"""CLI entry point for the sandboxed judge. See core.py for the grading logic."""
import argparse
import json
import sys
from pathlib import Path

from core import judge_submission
from languages import DEFAULT_LANGUAGE, LANGUAGES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--submission", required=True, help="path to submitted source file")
    parser.add_argument("--problem", required=True, help="path to problem directory")
    parser.add_argument("--language", default=DEFAULT_LANGUAGE, choices=sorted(LANGUAGES))
    args = parser.parse_args()

    submission_path = Path(args.submission).resolve()
    problem_dir = Path(args.problem).resolve()
    problem = json.loads((problem_dir / "problem.json").read_text())
    code = submission_path.read_text()

    print(f"Judging {submission_path.name} ({args.language}) against '{problem['title']}'\n")
    report = judge_submission(code, problem, args.language)

    for r in report["results"]:
        print(f"Test {r['test_case']}: {r['verdict']}  ({r['elapsed_seconds']}s)")
        if r["verdict"] != "PASS":
            print(f"  expected: {r['expected']!r}")
            print(f"  actual:   {r['actual']!r}")
            if r["stderr"]:
                print(f"  stderr:   {r['stderr'][:300]}")

    print(f"\n{report['passed']}/{report['total']} test cases passed.")
    sys.exit(0 if report["overall"] == "PASS" else 1)


if __name__ == "__main__":
    main()
