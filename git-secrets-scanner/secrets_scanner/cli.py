"""Command-line interface for git-secrets-scanner."""

import argparse
import json
import sys
import time

from secrets_scanner.classifier import using_ml_model
from secrets_scanner.git_history import is_git_repo, scan_git_history
from secrets_scanner.scanner import scan_directory

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
SEVERITY_COLOR = {
    "critical": "\033[91m",  # red
    "high": "\033[93m",      # yellow
    "medium": "\033[96m",    # cyan
    "low": "\033[90m",       # grey
}
RESET = "\033[0m"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="git-secrets-scanner",
        description="Scan a directory or git repository for leaked secrets "
        "(API keys, tokens, private keys, passwords) using regex + entropy "
        "detection, scored by a small ML classifier to cut false positives.",
    )
    parser.add_argument("--path", default=".", help="Path to the directory or git repo to scan (default: current directory)")
    parser.add_argument("--history", action="store_true", help="Also scan full git commit history (git log -p) for secrets that were committed then removed")
    parser.add_argument("--min-confidence", type=float, default=0.5, help="Minimum ML confidence score (0.0-1.0) required to report a finding (default: 0.5)")
    parser.add_argument("--severity", choices=["critical", "high", "medium", "low"], default=None, help="Only show findings at or above this severity")
    parser.add_argument("--json", action="store_true", help="Output findings as JSON instead of a human-readable table")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors in terminal output")
    return parser


def _severity_passes(severity: str, floor: str) -> bool:
    if floor is None:
        return True
    return SEVERITY_ORDER[severity] <= SEVERITY_ORDER[floor]


def _print_human(findings, use_color: bool, model_active: bool, elapsed: float):
    if not findings:
        print("\nNo secrets found above the confidence threshold. Nice and clean!\n")
        return

    findings_sorted = sorted(
        findings, key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), -f.confidence)
    )

    print(f"\nFound {len(findings_sorted)} potential secret(s):\n")
    print(f"{'SEVERITY':<9} {'CONF':<6} {'TYPE':<28} {'LOCATION':<45} SECRET (redacted)")
    print("-" * 120)
    for f in findings_sorted:
        color = SEVERITY_COLOR.get(f.severity, "") if use_color else ""
        reset = RESET if use_color else ""
        location = f"{f.file}:{f.line_number}"
        if f.source == "git_history":
            location += f" (commit {f.commit})"
        print(
            f"{color}{f.severity.upper():<9}{reset} "
            f"{f.confidence:<6.2f} {f.pattern_name:<28} {location:<45} {f.redacted()}"
        )

    severities_present = {f.severity for f in findings_sorted}
    print("\nSummary:")
    for sev in ["critical", "high", "medium", "low"]:
        count = sum(1 for f in findings_sorted if f.severity == sev)
        if count:
            print(f"  {sev:<9}: {count}")
    print(f"\nScoring engine: {'trained ML model (scikit-learn logistic regression)' if model_active else 'heuristic fallback (no trained model.pkl found)'}")
    print(f"Scan completed in {elapsed:.2f}s\n")


def _print_json(findings, model_active: bool, elapsed: float):
    payload = {
        "engine": "ml_model" if model_active else "heuristic_fallback",
        "elapsed_seconds": round(elapsed, 3),
        "finding_count": len(findings),
        "findings": [
            {
                "file": f.file,
                "line": f.line_number,
                "type": f.pattern_name,
                "description": f.description,
                "severity": f.severity,
                "confidence": round(f.confidence, 4),
                "secret_redacted": f.redacted(),
                "source": f.source,
                "commit": f.commit or None,
            }
            for f in findings
        ],
    }
    print(json.dumps(payload, indent=2))


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    start = time.time()
    findings = scan_directory(args.path, min_confidence=args.min_confidence)

    if args.history:
        if is_git_repo(args.path):
            try:
                findings.extend(scan_git_history(args.path, min_confidence=args.min_confidence))
            except RuntimeError as exc:
                print(f"Warning: git history scan failed: {exc}", file=sys.stderr)
        else:
            print(f"Warning: --history requested but '{args.path}' is not a git repository; skipping history scan.", file=sys.stderr)

    if args.severity:
        findings = [f for f in findings if _severity_passes(f.severity, args.severity)]

    elapsed = time.time() - start
    model_active = using_ml_model()

    if args.json:
        _print_json(findings, model_active, elapsed)
    else:
        _print_human(findings, use_color=not args.no_color, model_active=model_active, elapsed=elapsed)

    # Non-zero exit code if secrets were found, useful for CI gating.
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
