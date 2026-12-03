"""Integration test: Caretaker Stage 1 & 2 working together."""

import unittest
import tempfile
import os
import time
from unittest.mock import Mock
from companion_state import CompanionState
from caretaker_store import CaretakerStore
from caretaker_scheduler import CaretakerScheduler


class TestCaretakerIntegration(unittest.TestCase):
    """Integration test: Store + Scheduler."""

    def setUp(self):
        """Setup shared state, store, and scheduler."""
        self.temp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        self.db_path = self.temp_db.name
        self.temp_db.close()
        self.state = CompanionState()
        self.store = CaretakerStore(db_path=self.db_path, state=self.state)
        self.scheduler = CaretakerScheduler(self.state)

    def tearDown(self):
        """Cleanup."""
        if self.scheduler.scheduler.running:
            self.scheduler.stop()
        if os.path.exists(self.db_path):
            os.unlink(self.db_path)

    def test_store_and_scheduler_thread_safe(self):
        """Test that store and scheduler share state safely."""
        import threading

        results = []

        def insert_in_thread():
            for i in range(5):
                row_id = self.store.insert_entry(i % 5 + 1, 3, 3, 3, f"Entry {i}")
                results.append(row_id)

        def read_in_thread():
            time.sleep(0.1)  # Let inserts start
            entries = self.store.get_entries(days_back=7)
            results.append(len(entries))

        t1 = threading.Thread(target=insert_in_thread)
        t2 = threading.Thread(target=read_in_thread)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Should have 5 insert IDs + 1 entry count
        self.assertEqual(len(results), 6)

    def test_scheduler_fires_and_calls_store(self):
        """Test that a scheduler job can write to the store."""
        callback_fired = []

        def callback(job_name):
            # Simulate a check-in job writing to store
            row_id = self.store.insert_entry(5, 4, 3, 2, "Scheduler check-in")
            callback_fired.append(row_id)

        self.scheduler.register_callback("test_job", callback)
        # Manually fire job (bypasses schedule timing)
        self.scheduler._job_wrapper("test_job")

        # Verify entry was written
        self.assertEqual(len(callback_fired), 1)
        entries = self.store.get_entries(days_back=7)
        self.assertGreater(len(entries), 0)
        self.assertEqual(entries[0]["note"], "Scheduler check-in")

    def test_daemon_workflow_sketch(self):
        """
        Sketch of daemon workflow: scheduler fires -> job callback writes to store.

        This is a simplified version of what Stage 4 (voice check-in) will do.
        """
        # Setup jobs
        self.scheduler.add_daily_job("morning_checkin", hour=8, minute=0, enabled=True)
        self.scheduler.add_daily_job("evening_reflection", hour=20, minute=0, enabled=True)

        # Register callbacks
        def morning_callback(job_name):
            # In Stage 4, this prompts user for voice input and saves result
            self.store.insert_entry(5, 4, 3, 2, "Morning check-in completed")

        def evening_callback(job_name):
            self.store.insert_entry(4, 3, 2, 1, "Evening reflection completed")

        self.scheduler.register_callback("morning_checkin", morning_callback)
        self.scheduler.register_callback("evening_reflection", evening_callback)

        # Simulate scheduler firing (normally happens at scheduled times)
        self.scheduler._job_wrapper("morning_checkin")
        self.scheduler._job_wrapper("evening_reflection")

        # Verify entries were saved
        entries = self.store.get_entries(days_back=7)
        self.assertEqual(len(entries), 2)

        # Verify stats work
        stats = self.store.get_stats(days_back=7)
        self.assertIn("communication", stats)
        self.assertGreater(stats["avg_overall"], 0)

    def test_quiet_hours_prevent_unwanted_notifications(self):
        """Test that quiet hours prevent scheduler jobs from firing."""
        from unittest.mock import patch

        callback = Mock()
        self.scheduler.register_callback("test_job", callback)

        # Set quiet hours to include current time
        with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_START", 0):
            with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_END", 23):
                # Job should be suppressed
                self.scheduler._job_wrapper("test_job")
                callback.assert_not_called()

        # Outside quiet hours, job should fire
        with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_START", 22):
            with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_END", 8):
                with patch("caretaker_scheduler.datetime") as mock_dt:
                    mock_dt.now.return_value.hour = 12  # Noon, outside quiet hours
                    sched = CaretakerScheduler(self.state)
                    callback2 = Mock()
                    sched.register_callback("test_job2", callback2)
                    sched._job_wrapper("test_job2")
                    callback2.assert_called_once()


if __name__ == "__main__":
    unittest.main()
