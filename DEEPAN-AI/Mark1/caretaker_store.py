"""Local SQLite store for wellbeing entries (Stage 1)."""

import sqlite3
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, List, Tuple
from companion_state import CompanionState

logger = logging.getLogger(__name__)


class CaretakerStore:
    """Thread-safe SQLite store for wellbeing entries."""

    def __init__(self, db_path: str = "caretaker.db", state: Optional[CompanionState] = None):
        """
        Initialize the store.

        Args:
            db_path: Path to SQLite database file.
            state: Shared companion state for thread-safety (uses its lock).
        """
        self.db_path = db_path
        self.state = state
        self._init_db()

    def _init_db(self) -> None:
        """Initialize database schema if not exists."""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS wellbeing_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    communication INT NOT NULL CHECK (communication BETWEEN 1 AND 5),
                    discipline INT NOT NULL CHECK (discipline BETWEEN 1 AND 5),
                    social INT NOT NULL CHECK (social BETWEEN 1 AND 5),
                    mindset INT NOT NULL CHECK (mindset BETWEEN 1 AND 5),
                    note TEXT,
                    entry_type TEXT DEFAULT 'checkin'
                )
                """
            )
            conn.commit()
            conn.close()
            logger.info(f"Caretaker store initialized: {self.db_path}")
        except sqlite3.Error as e:
            logger.error(f"Database initialization failed: {e}")
            raise

    def _get_lock(self):
        """Get thread lock from state if available, else dummy lock."""
        if self.state:
            return self.state._lock
        # Fallback: no locking if state not provided
        from contextlib import nullcontext
        return nullcontext()

    def insert_entry(
        self,
        communication: int,
        discipline: int,
        social: int,
        mindset: int,
        note: str = "",
        entry_type: str = "checkin",
    ) -> int:
        """
        Insert a wellbeing entry (thread-safe).

        Args:
            communication: Rating 1-5.
            discipline: Rating 1-5.
            social: Rating 1-5.
            mindset: Rating 1-5.
            note: Optional free-text note.
            entry_type: 'checkin', 'nudge_feedback', etc.

        Returns:
            Row ID of inserted entry.

        Raises:
            ValueError: If ratings out of range.
            sqlite3.Error: If database error.
        """
        for val in [communication, discipline, social, mindset]:
            if not (1 <= val <= 5):
                raise ValueError(f"Rating must be 1-5, got {val}")

        with self._get_lock():
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO wellbeing_entries
                    (communication, discipline, social, mindset, note, entry_type)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (communication, discipline, social, mindset, note, entry_type),
                )
                conn.commit()
                row_id = cursor.lastrowid
                conn.close()
                logger.info(f"Entry inserted: id={row_id}, type={entry_type}")
                return row_id
            except sqlite3.Error as e:
                logger.error(f"Insert failed: {e}")
                raise

    def get_entries(self, days_back: int = 7) -> List[Dict]:
        """
        Get entries from last N days (thread-safe).

        Args:
            days_back: Number of days to retrieve (default 7).

        Returns:
            List of entry dicts, newest first.
        """
        with self._get_lock():
            try:
                conn = sqlite3.connect(self.db_path)
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()

                cutoff = datetime.now() - timedelta(days=days_back)
                cursor.execute(
                    """
                    SELECT * FROM wellbeing_entries
                    WHERE timestamp >= ?
                    ORDER BY timestamp DESC
                    """,
                    (cutoff.isoformat(),),
                )

                rows = [dict(row) for row in cursor.fetchall()]
                conn.close()
                logger.debug(f"Retrieved {len(rows)} entries from last {days_back} days")
                return rows
            except sqlite3.Error as e:
                logger.error(f"Query failed: {e}")
                return []

    def get_today(self) -> Optional[Dict]:
        """
        Get today's entry if exists (thread-safe).

        Returns:
            Entry dict or None.
        """
        with self._get_lock():
            try:
                conn = sqlite3.connect(self.db_path)
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()

                today = datetime.now().date()
                cursor.execute(
                    """
                    SELECT * FROM wellbeing_entries
                    WHERE DATE(timestamp) = ?
                    LIMIT 1
                    """,
                    (today.isoformat(),),
                )

                row = cursor.fetchone()
                conn.close()
                return dict(row) if row else None
            except sqlite3.Error as e:
                logger.error(f"Query failed: {e}")
                return None

    def get_stats(self, days_back: int = 7) -> Dict[str, float]:
        """
        Get average ratings per pillar over N days (thread-safe).

        Args:
            days_back: Number of days to analyze.

        Returns:
            Dict with keys: communication, discipline, social, mindset, avg_overall.
        """
        with self._get_lock():
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()

                cutoff = datetime.now() - timedelta(days=days_back)
                cursor.execute(
                    """
                    SELECT
                        AVG(communication) as communication,
                        AVG(discipline) as discipline,
                        AVG(social) as social,
                        AVG(mindset) as mindset
                    FROM wellbeing_entries
                    WHERE timestamp >= ?
                    """,
                    (cutoff.isoformat(),),
                )

                row = cursor.fetchone()
                conn.close()

                if row and row[0] is not None:
                    stats = {
                        "communication": round(row[0], 2),
                        "discipline": round(row[1], 2),
                        "social": round(row[2], 2),
                        "mindset": round(row[3], 2),
                    }
                    stats["avg_overall"] = round(sum(stats.values()) / 4, 2)
                    logger.debug(f"Stats computed: {stats}")
                    return stats
                else:
                    logger.debug("No entries found for stats")
                    return {}
            except sqlite3.Error as e:
                logger.error(f"Stats query failed: {e}")
                return {}

    def delete_entries_before(self, days_back: int = 90) -> int:
        """
        Delete entries older than N days (for cleanup).

        Args:
            days_back: Delete entries older than this many days.

        Returns:
            Number of rows deleted.
        """
        with self._get_lock():
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()

                cutoff = datetime.now() - timedelta(days=days_back)
                cursor.execute(
                    "DELETE FROM wellbeing_entries WHERE timestamp < ?",
                    (cutoff.isoformat(),),
                )
                conn.commit()
                deleted = cursor.rowcount
                conn.close()
                logger.info(f"Deleted {deleted} entries older than {days_back} days")
                return deleted
            except sqlite3.Error as e:
                logger.error(f"Delete failed: {e}")
                raise
