"""Optional git history scan: runs `git log -p` and inspects every added
line (diff lines starting with '+') across all commits. This catches
secrets that were committed and later removed but still live in history.
"""

import re
import subprocess

from secrets_scanner.scanner import scan_text

_FILE_HEADER_RE = re.compile(r"^\+\+\+ b/(.+)$")
_COMMIT_HEADER_RE = re.compile(r"^commit ([0-9a-f]{7,40})")


def _run_git_log(repo_path: str) -> str:
    try:
        result = subprocess.run(
            ["git", "log", "-p", "--all", "--full-history"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(f"Failed to run git log: {exc}")
    if result.returncode != 0:
        raise RuntimeError(f"git log failed: {result.stderr.strip()}")
    return result.stdout


def scan_git_history(repo_path: str, min_confidence: float = 0.5) -> list:
    """Scan the full git history (all commits, all branches) for secrets
    that appear on added ("+") lines of any diff. Returns Finding objects
    with source="git_history" and the originating commit hash set.
    """
    raw = _run_git_log(repo_path)

    findings = []
    current_commit = ""
    current_file = "(unknown file)"
    # Buffer added-lines per file within a commit so line numbers in output
    # are relative to that buffered chunk (git log -p doesn't give a stable
    # absolute line number for historical blobs, so we report the position
    # within the diff hunk instead).
    added_lines_buffer = []

    def flush():
        nonlocal added_lines_buffer
        if added_lines_buffer:
            text = "\n".join(added_lines_buffer)
            findings.extend(
                scan_text(
                    text,
                    current_file,
                    min_confidence,
                    source="git_history",
                    commit=current_commit,
                )
            )
        added_lines_buffer = []

    for line in raw.splitlines():
        commit_match = _COMMIT_HEADER_RE.match(line)
        if commit_match:
            flush()
            current_commit = commit_match.group(1)[:12]
            continue

        file_match = _FILE_HEADER_RE.match(line)
        if file_match:
            flush()
            current_file = file_match.group(1)
            continue

        if line.startswith("+") and not line.startswith("+++"):
            added_lines_buffer.append(line[1:])

    flush()
    return findings


def is_git_repo(path: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=path,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0 and result.stdout.strip() == "true"
    except (OSError, subprocess.SubprocessError):
        return False
