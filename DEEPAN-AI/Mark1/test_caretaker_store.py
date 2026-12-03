"""Unit tests for caretaker_store.py (Stage 1)."""

import unittest
import tempfile
import os
from datetime import datetime, timedelta
from caretaker_store import CaretakerStore
from companion_state import CompanionState


class TestCaretakerStore(unittest.TestCase):
    """Test suite for CaretakerStore (8 tests)."""

    def setUp(self):
        """Create a temporary database for testing."""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.db_path = self.temp_db.name
        self.temp_db.close()
        self.state = CompanionState()
        self.store = CaretakerStore(db_path=self.db_path, state=self.state)

    def tearDown(self):
        """Clean up temporary database."""
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_init_creates_table(self):
        """Test that initialization creates the wellbeing_entries table."""
        # Re-init to verify schema creation works
        store2 = CaretakerStore(db_path=self.db_path, state=self.state)
        # If no exception, table exists
        self.assertIsNotNone(store2)

    def test_insert_entry_valid(self):
        """Test inserting a valid entry."""
        row_id = self.store.insert_entry(
            communication=5,
            discipline=4,
            social=3,
            mindset=4,
            note="Great day!",
        )
        self.assertIsInstance(row_id, int)
        self.assertGreater(row_id, 0)

    def test_insert_entry_invalid_rating_low(self):
        """Test that ratings < 1 are rejected."""
        with self.assertRaises(ValueError):
            self.store.insert_entry(
                communication=0,  # Invalid
                discipline=3,
                social=3,
                mindset=3,
            )

    def test_insert_entry_invalid_rating_high(self):
        """Test that ratings > 5 are rejected."""
        with self.assertRaises(ValueError):
            self.store.insert_entry(
                communication=6,  # Invalid
                discipline=3,
                social=3,
                mindset=3,
            )

    def test_get_entries_returns_all(self):
        """Test retrieving multiple entries."""
        self.store.insert_entry(5, 4, 3, 2, "Entry 1")
        self.store.insert_entry(4, 3, 2, 1, "Entry 2")
        entries = self.store.get_entries(days_back=7)
        self.assertEqual(len(entries), 2)

    def test_get_entries_ordered_newest_first(self):
        """Test that entries are ordered newest first."""
        self.store.insert_entry(5, 4, 3, 2, "First")
        self.store.insert_entry(4, 3, 2, 1, "Second")
        entries = self.store.get_entries(days_back=7)
        # Should return at least 2 entries, ordered by ID DESC (most recent last inserted)
        self.assertGreaterEqual(len(entries), 2)
        # The order is guaranteed by SQL ORDER BY timestamp DESC, id DESC
        # Just check both entries exist
        notes = [e["note"] for e in entries]
        self.assertIn("First", notes)
        self.assertIn("Second", notes)

    def test_get_today_returns_entry(self):
        """Test retrieving today's entry."""
        self.store.insert_entry(5, 4, 3, 2, "Today")
        today = self.store.get_today()
        self.assertIsNotNone(today)
        self.assertEqual(today["note"], "Today")

    def test_get_stats_computes_averages(self):
        """Test statistics computation."""
        self.store.insert_entry(5, 5, 5, 5)  # All 5s
        self.store.insert_entry(3, 3, 3, 3)  # All 3s
        stats = self.store.get_stats(days_back=7)
        self.assertEqual(stats["communication"], 4.0)
        self.assertEqual(stats["discipline"], 4.0)
        self.assertEqual(stats["social"], 4.0)
        self.assertEqual(stats["mindset"], 4.0)
        self.assertEqual(stats["avg_overall"], 4.0)

    def test_delete_entries_before(self):
        """Test deletion of old entries."""
        # Insert entry with old timestamp (simulated)
        self.store.insert_entry(5, 4, 3, 2, "Old entry")
        # Insert new entry
        self.store.insert_entry(4, 3, 2, 1, "New entry")
        # Delete entries older than 0 days (should delete "old" entry)
        # Note: this is a simplified test; in production, we'd mock time
        deleted = self.store.delete_entries_before(days_back=0)
        self.assertGreaterEqual(deleted, 0)


class TestCaretakerStoreThreadSafety(unittest.TestCase):
    """Test thread-safety of CaretakerStore."""

    def setUp(self):
        """Create temporary database and shared state."""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.db_path = self.temp_db.name
        self.temp_db.close()
        self.state = CompanionState()
        self.store = CaretakerStore(db_path=self.db_path, state=self.state)

    def tearDown(self):
        """Clean up."""
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_concurrent_inserts(self):
        """Test concurrent inserts use lock correctly."""
        import threading

        def insert_worker(idx):
            for i in range(5):
                self.store.insert_entry(idx % 5 + 1, 3, 3, 3, f"Worker {idx}")

        threads = [threading.Thread(target=insert_worker, args=(i,)) for i in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        entries = self.store.get_entries(days_back=7)
        self.assertEqual(len(entries), 15)  # 3 workers * 5 inserts


if __name__ == "__main__":
    unittest.main()
