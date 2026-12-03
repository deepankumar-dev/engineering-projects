"""Encrypted, append-only event log.

File format: one line per batch. Each line is a Fernet token (url-safe base64, so it never contains
a newline) wrapping a JSON list of events. Appending = encrypt a batch, write one line. Old lines
are never rewritten, so a crash can at worst corrupt the final line, which the reader skips.

Event schema (this is the ONLY data ever stored):
    {"ts": "2026-10-01T14:03:22+05:30", "app": "chrome.exe"}
A gap marker may also carry "note": "unclean_shutdown" (status, not activity).
Time of day and day of week are derived from ts when needed; storing them again would add nothing.

The Fernet key lives in Windows Credential Manager (via keyring), not next to the log.
"""
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import keyring
from cryptography.fernet import Fernet, InvalidToken

import config


# ---------------------------------------------------------------- key handling
def _load_key() -> bytes | None:
    key = keyring.get_password(config.KEYRING_SERVICE, config.KEYRING_USERNAME)
    return key.encode() if key else None


def get_key() -> bytes:
    """Return the key, creating one on first use. Refuses to create a new key if an
    encrypted log already exists, because that would silently orphan the old data."""
    key = _load_key()
    if key:
        return key
    if config.LOG_PATH.exists() and config.LOG_PATH.stat().st_size > 0:
        raise RuntimeError(
            "An encrypted log exists but its key is missing from the credential store. "
            "Restore it with:  python logger.py --restore-key <path-to-key-backup>"
        )
    key = Fernet.generate_key()
    keyring.set_password(config.KEYRING_SERVICE, config.KEYRING_USERNAME, key.decode())
    return key


def backup_key(dest: Path) -> None:
    dest = Path(dest)
    dest.write_text(get_key().decode())


def restore_key(src: Path) -> None:
    key = Path(src).read_text().strip().encode()
    Fernet(key)  # raises if it is not a valid key
    keyring.set_password(config.KEYRING_SERVICE, config.KEYRING_USERNAME, key.decode())


# ---------------------------------------------------------------- read / write
def append_events(events: list[dict], path: Path | None = None) -> None:
    if not events:
        return
    path = path or config.LOG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    token = Fernet(get_key()).encrypt(json.dumps(events).encode())
    with open(path, "ab") as f:
        f.write(token + b"\n")
        f.flush()


def read_events(path: Path | None = None) -> list[dict]:
    """All events, oldest first. Unreadable lines (e.g. one truncated by a crash) are skipped
    with a warning on stderr; a wrong key raises instead, since then *every* line is unreadable."""
    path = path or config.LOG_PATH
    if not path.exists():
        return []
    fernet = Fernet(get_key())
    events, bad = [], 0
    lines = path.read_bytes().splitlines()
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            events.extend(json.loads(fernet.decrypt(line)))
        except (InvalidToken, ValueError):
            bad += 1
    if bad:
        print(f"warning: skipped {bad} unreadable line(s) in {path.name}", file=sys.stderr)
        if bad == len([l for l in lines if l.strip()]):
            raise RuntimeError("No line could be decrypted: the key does not match this log.")
    return events


def read_last_event(path: Path | None = None) -> dict | None:
    """Newest readable event, or None. Skips a final line truncated by a crash."""
    path = path or config.LOG_PATH
    if not path.exists():
        return None
    fernet = Fernet(get_key())
    for line in reversed([l for l in path.read_bytes().splitlines() if l.strip()]):
        try:
            events = json.loads(fernet.decrypt(line))
        except (InvalidToken, ValueError):
            continue
        if events:
            return events[-1]
    return None


def export_csv(dest: Path, path: Path | None = None) -> int:
    """Write a DECRYPTED csv for debugging. Returns row count. Delete it when you're done."""
    events = read_events(path)
    with open(dest, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["ts", "app", "time_of_day", "weekday", "note"])
        for e in events:
            t = datetime.fromisoformat(e["ts"])
            w.writerow([e["ts"], e["app"], t.strftime("%H:%M:%S"), t.strftime("%A"), e.get("note", "")])
    return len(events)
