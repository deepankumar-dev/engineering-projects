"""SQLite helpers and schema management for credential-leak-monitor.

All "breach" data in this project is SYNTHETIC / SIMULATED. See README.md for
the scope decision: we do not crawl the dark web or any real underground
marketplace. Breach names like "ExampleForum2023Leak" are fictional.
"""
import os
import sqlite3
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "data", "leak_monitor.db")


def get_db_path():
    return os.environ.get("LEAK_MONITOR_DB", DEFAULT_DB_PATH)


def get_connection(db_path=None):
    db_path = db_path or get_db_path()
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS breaches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    breach_date TEXT NOT NULL,
    description TEXT,
    is_synthetic INTEGER NOT NULL DEFAULT 1,
    added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS breach_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    breach_id INTEGER NOT NULL REFERENCES breaches(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    username TEXT,
    password_hash TEXT,
    leaked_fields TEXT NOT NULL  -- JSON list, e.g. ["email","password_hash","username"]
);
CREATE INDEX IF NOT EXISTS idx_breach_records_email ON breach_records(email);

CREATE TABLE IF NOT EXISTS watchlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    identity TEXT NOT NULL,       -- email address being watched
    source TEXT,                  -- 'manual' or the domain it was expanded from
    created_at TEXT NOT NULL,
    UNIQUE(identity)
);

CREATE TABLE IF NOT EXISTS exposures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    watch_id INTEGER NOT NULL REFERENCES watchlist(id) ON DELETE CASCADE,
    breach_id INTEGER NOT NULL REFERENCES breaches(id) ON DELETE CASCADE,
    source TEXT NOT NULL DEFAULT 'local_simulated',  -- 'local_simulated' or 'hibp'
    first_detected_at TEXT NOT NULL,
    UNIQUE(watch_id, breach_id, source)
);
"""


def init_db(db_path=None):
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def now_iso():
    return datetime.now(timezone.utc).isoformat()
