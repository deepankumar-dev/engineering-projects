"""SQLite persistence for submissions and their verdicts."""
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "submissions" / "judge.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
    id TEXT PRIMARY KEY,
    problem_id TEXT NOT NULL,
    code TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'python',
    created_at TEXT NOT NULL,
    passed INTEGER NOT NULL,
    total INTEGER NOT NULL,
    overall TEXT NOT NULL,
    results_json TEXT NOT NULL
);
"""


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(SCHEMA)
        try:
            conn.execute("ALTER TABLE submissions ADD COLUMN language TEXT NOT NULL DEFAULT 'python'")
        except sqlite3.OperationalError:
            pass  # column already exists (pre-existing db from before multi-language support)


def save_submission(problem_id: str, code: str, report: dict, language: str = "python") -> str:
    submission_id = uuid.uuid4().hex
    with _connect() as conn:
        conn.execute(
            "INSERT INTO submissions (id, problem_id, code, language, created_at, passed, total, overall, results_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                submission_id,
                problem_id,
                code,
                language,
                datetime.now(timezone.utc).isoformat(),
                report["passed"],
                report["total"],
                report["overall"],
                json.dumps(report["results"]),
            ),
        )
    return submission_id


def get_submission(submission_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM submissions WHERE id = ?", (submission_id,)
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "problem_id": row["problem_id"],
        "code": row["code"],
        "language": row["language"],
        "created_at": row["created_at"],
        "passed": row["passed"],
        "total": row["total"],
        "overall": row["overall"],
        "results": json.loads(row["results_json"]),
    }


def list_submissions(problem_id: str | None = None, limit: int = 50) -> list[dict]:
    query = "SELECT id, problem_id, created_at, passed, total, overall FROM submissions"
    params = ()
    if problem_id:
        query += " WHERE problem_id = ?"
        params = (problem_id,)
    query += " ORDER BY created_at DESC LIMIT ?"
    params = params + (limit,)
    with _connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]
