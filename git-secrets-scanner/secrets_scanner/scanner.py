"""Core scanning logic: walks a directory tree (working tree scan) and
applies every regex pattern from detectors.py to each text file, then scores
each candidate with the ML classifier / heuristic fallback.
"""

import os
from dataclasses import dataclass, field

from secrets_scanner.classifier import score_finding
from secrets_scanner.detectors import PATTERNS

DEFAULT_IGNORE_DIRS = {
    ".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build",
    ".mypy_cache", ".pytest_cache", "site-packages", ".tox", "egg-info",
}

# Skip files we know are binary/media so we don't waste time / choke on
# decoding errors.
DEFAULT_IGNORE_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".pdf",
    ".zip", ".tar", ".gz", ".7z", ".rar", ".exe", ".dll", ".so", ".dylib",
    ".pyc", ".class", ".jar", ".woff", ".woff2", ".ttf", ".eot", ".mp3",
    ".mp4", ".mov", ".avi", ".db", ".sqlite", ".sqlite3", ".lock",
}

MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5MB, skip huge files


@dataclass
class Finding:
    file: str
    line_number: int
    pattern_name: str
    description: str
    severity: str
    matched_text: str
    confidence: float
    source: str = "working_tree"  # or "git_history"
    commit: str = ""

    def redacted(self) -> str:
        """Return the matched text with the middle masked out, for safe
        display (we never want to print full secrets to a terminal/log)."""
        s = self.matched_text
        if len(s) <= 8:
            return s[:2] + "*" * max(0, len(s) - 2)
        return s[:4] + "*" * (len(s) - 8) + s[-4:]


def _should_skip_dir(dirname: str) -> bool:
    return dirname in DEFAULT_IGNORE_DIRS or dirname.endswith(".egg-info")


def _should_skip_file(path: str) -> bool:
    _, ext = os.path.splitext(path)
    if ext.lower() in DEFAULT_IGNORE_EXTS:
        return True
    try:
        if os.path.getsize(path) > MAX_FILE_SIZE_BYTES:
            return True
    except OSError:
        return True
    return False


def iter_text_files(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not _should_skip_dir(d)]
        for fname in filenames:
            path = os.path.join(dirpath, fname)
            if _should_skip_file(path):
                continue
            yield path


def scan_text(content: str, file_label: str, min_confidence: float, source: str = "working_tree",
              commit: str = "") -> list:
    """Apply all patterns to a block of text (a file's contents, or a diff
    hunk from git history) and return scored Finding objects."""
    findings = []
    lines = content.splitlines()
    for line_number, line in enumerate(lines, start=1):
        for pattern in PATTERNS:
            for match in pattern.regex.finditer(line):
                # Prefer the last capture group if the pattern has one
                # (e.g. "password" = "<value>"), else the whole match.
                secret_value = match.group(match.lastindex) if match.lastindex else match.group(0)
                if not secret_value:
                    continue
                confidence = score_finding(secret_value, line, pattern.severity)
                if confidence < min_confidence:
                    continue
                findings.append(
                    Finding(
                        file=file_label,
                        line_number=line_number,
                        pattern_name=pattern.name,
                        description=pattern.description,
                        severity=pattern.severity,
                        matched_text=secret_value,
                        confidence=confidence,
                        source=source,
                        commit=commit,
                    )
                )
    return findings


def scan_file(path: str, root: str, min_confidence: float) -> list:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except (OSError, UnicodeDecodeError):
        return []
    rel_path = os.path.relpath(path, root)
    return scan_text(content, rel_path, min_confidence, source="working_tree")


def scan_directory(root: str, min_confidence: float = 0.5) -> list:
    """Scan every text file under root (the working tree scan)."""
    all_findings = []
    for path in iter_text_files(root):
        all_findings.extend(scan_file(path, root, min_confidence))
    return all_findings
