"""Parse sshd auth.log lines into Event rows and bulk-load them into SQLite.

Re-running ingestion on the same file is safe: each line is hashed and the
hash has a unique constraint, so duplicate lines are silently skipped.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models import Event, get_session

LOG_YEAR_FALLBACK = 2026  # syslog lines have no year; assume current year for demo data

LINE_RE = re.compile(
    r"^(?P<month>\w{3})\s+(?P<day>\d{1,2})\s+(?P<time>\d{2}:\d{2}:\d{2})\s+"
    r"\S+\s+sshd\[\d+\]:\s+"
    r"(?P<body>Accepted password for (?P<succ_user>\S+) from (?P<succ_ip>[\d.:a-fA-F]+) port \d+ ssh2"
    r"|Failed password for (invalid user )?(?P<fail_user>\S+) from (?P<fail_ip>[\d.:a-fA-F]+) port \d+ ssh2)"
)

INVALID_USER_RE = re.compile(r"Failed password for invalid user")


def parse_line(line: str, year: int = LOG_YEAR_FALLBACK) -> dict | None:
    """Return a dict of parsed fields, or None if the line doesn't match."""
    m = LINE_RE.match(line.strip())
    if not m:
        return None

    ts = datetime.strptime(f"{year} {m['month']} {m['day']} {m['time']}", "%Y %b %d %H:%M:%S")

    if m["succ_user"]:
        return {
            "timestamp": ts,
            "source_ip": m["succ_ip"],
            "username": m["succ_user"],
            "action": "login_success",
            "success": True,
        }

    invalid = bool(INVALID_USER_RE.search(line))
    return {
        "timestamp": ts,
        "source_ip": m["fail_ip"],
        "username": m["fail_user"],
        "action": "invalid_user" if invalid else "login_failure",
        "success": False,
    }


def line_hash(line: str) -> str:
    return hashlib.sha256(line.strip().encode("utf-8")).hexdigest()


def ingest_file(log_path: str, session: Session | None = None, db_path: str = "data/logs.db") -> dict:
    owns_session = session is None
    if session is None:
        session = get_session(db_path)

    inserted = 0
    skipped_duplicate = 0
    skipped_malformed = 0

    existing_hashes = {h for (h,) in session.execute(select(Event.line_hash))}

    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            raw_line = raw_line.rstrip("\n")
            if not raw_line.strip():
                continue
            h = line_hash(raw_line)
            if h in existing_hashes:
                skipped_duplicate += 1
                continue

            parsed = parse_line(raw_line)
            if parsed is None:
                skipped_malformed += 1
                continue

            event = Event(line_hash=h, raw_line=raw_line, **parsed)
            session.add(event)
            existing_hashes.add(h)
            inserted += 1

    session.commit()
    if owns_session:
        session.close()

    return {
        "inserted": inserted,
        "skipped_duplicate": skipped_duplicate,
        "skipped_malformed": skipped_malformed,
    }


if __name__ == "__main__":
    import sys

    log_file = sys.argv[1] if len(sys.argv) > 1 else "data/auth.log"
    result = ingest_file(log_file)
    print(f"Ingested {log_file}: {result}")
