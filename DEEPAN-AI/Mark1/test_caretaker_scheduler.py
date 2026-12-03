"""Unit tests for caretaker_scheduler.py (Stage 2)."""

import unittest
import time
from unittest.mock import Mock, patch
from datetime import datetime, timedelta
from caretaker_scheduler import CaretakerScheduler
from companion_state import CompanionState


class TestCaretakerScheduler(unittest.TestCase):
    """Test suite for CaretakerScheduler (8 tests)."""

    def setUp(self):
        """Create scheduler and state."""
        self.state = CompanionState()
        self.scheduler = CaretakerScheduler(self.state)

    def tearDown(self):
        """Clean up scheduler."""
        if self.scheduler.scheduler.running:
            self.scheduler.stop()

    def test_init_creates_scheduler(self):
        """Test initialization."""
        self.assertIsNotNone(self.scheduler.scheduler)
        self.assertTrue(self.scheduler.is_enabled)
        self.assertEqual(len(self.scheduler.jobs_config), 0)

    def test_add_daily_job_valid(self):
        """Test adding a valid daily job."""
        self.scheduler.add_daily_job("test_job", hour=8, minute=30)
        self.assertIn("test_job", self.scheduler.jobs_config)
        self.assertEqual(self.scheduler.jobs_config["test_job"]["type"], "daily")
        self.assertEqual(self.scheduler.jobs_config["test_job"]["hour"], 8)
        self.assertEqual(self.scheduler.jobs_config["test_job"]["minute"], 30)

    def test_add_daily_job_invalid_hour(self):
        """Test that invalid hour raises ValueError."""
        with self.assertRaises(ValueError):
            self.scheduler.add_daily_job("bad_job", hour=25, minute=0)

    def test_add_daily_job_invalid_minute(self):
        """Test that invalid minute raises ValueError."""
        with self.assertRaises(ValueError):
            self.scheduler.add_daily_job("bad_job", hour=12, minute=60)

    def test_add_interval_job_valid(self):
        """Test adding a valid interval job."""
        self.scheduler.add_interval_job("interval_job", minutes=45)
        self.assertIn("interval_job", self.scheduler.jobs_config)
        self.assertEqual(self.scheduler.jobs_config["interval_job"]["type"], "interval")
        self.assertEqual(self.scheduler.jobs_config["interval_job"]["minutes"], 45)

    def test_add_interval_job_invalid_minutes(self):
        """Test that invalid minutes raises ValueError."""
        with self.assertRaises(ValueError):
            self.scheduler.add_interval_job("bad_job", minutes=0)

    def test_register_and_fire_callback(self):
        """Test callback registration and execution."""
        callback = Mock()
        self.scheduler.register_callback("test_job", callback)
        self.scheduler.add_daily_job("test_job", hour=8, minute=0)
        self.scheduler.start()

        # Manually trigger the job
        self.scheduler._job_wrapper("test_job")

        callback.assert_called_once_with("test_job")
        self.scheduler.stop()

    def test_quiet_hours_suppression(self):
        """Test that jobs are suppressed during quiet hours."""
        # Set quiet hours to current time
        with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_START", 0):
            with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_END", 23):
                callback = Mock()
                self.scheduler.register_callback("test_job", callback)
                self.scheduler._job_wrapper("test_job")
                # Callback should NOT be called (suppressed by quiet hours)
                callback.assert_not_called()

    def test_pause_and_resume(self):
        """Test pausing and resuming scheduler."""
        self.assertTrue(self.scheduler.is_enabled)
        self.scheduler.pause()
        self.assertFalse(self.scheduler.is_enabled)
        self.scheduler.resume()
        self.assertTrue(self.scheduler.is_enabled)


class TestCaretakerSchedulerJobs(unittest.TestCase):
    """Test job management in CaretakerScheduler."""

    def setUp(self):
        """Create scheduler."""
        self.state = CompanionState()
        self.scheduler = CaretakerScheduler(self.state)

    def tearDown(self):
        """Clean up."""
        if self.scheduler.scheduler.running:
            self.scheduler.stop()

    def test_get_next_job_time(self):
        """Test retrieving next scheduled time."""
        self.scheduler.add_daily_job("test_job", hour=8, minute=0, enabled=True)
        self.scheduler.start()
        next_time = self.scheduler.get_next_job_time("test_job")
        self.assertIsNotNone(next_time)
        self.assertIsInstance(next_time, datetime)
        self.scheduler.stop()

    def test_list_jobs(self):
        """Test listing all jobs."""
        self.scheduler.add_daily_job("job1", hour=8, minute=0, enabled=True)
        self.scheduler.add_daily_job("job2", hour=20, minute=0, enabled=True)
        self.scheduler.start()
        jobs = self.scheduler.list_jobs()
        self.assertEqual(len(jobs), 2)
        job_names = [j["name"] for j in jobs]
        self.assertIn("job1", job_names)
        self.assertIn("job2", job_names)
        self.scheduler.stop()

    def test_snooze_job(self):
        """Test snoozing a job."""
        self.scheduler.add_daily_job("test_job", hour=8, minute=0, enabled=True)
        self.scheduler.start()
        self.assertIsNotNone(self.scheduler.get_next_job_time("test_job"))
        self.scheduler.snooze_job("test_job", minutes=15)
        # Job should still exist after snooze
        self.assertIsNotNone(self.scheduler.get_next_job_time("test_job"))
        self.scheduler.stop()

    def test_duplicate_job_rejected(self):
        """Test that duplicate job names are rejected."""
        self.scheduler.add_daily_job("duplicate", hour=8, minute=0)
        # Try to add again
        self.scheduler.add_daily_job("duplicate", hour=9, minute=0)
        # Config should still have original job
        self.assertEqual(self.scheduler.jobs_config["duplicate"]["hour"], 8)

    def test_disabled_job_not_scheduled(self):
        """Test that disabled=False jobs are not scheduled."""
        self.scheduler.add_daily_job("disabled_job", hour=8, minute=0, enabled=False)
        self.scheduler.start()
        jobs = self.scheduler.list_jobs()
        job_names = [j["name"] for j in jobs]
        self.assertNotIn("disabled_job", job_names)
        self.scheduler.stop()


class TestCaretakerSchedulerQuietHours(unittest.TestCase):
    """Test quiet hours logic."""

    def setUp(self):
        """Create scheduler."""
        self.state = CompanionState()
        self.scheduler = CaretakerScheduler(self.state)

    def tearDown(self):
        """Clean up."""
        if self.scheduler.scheduler.running:
            self.scheduler.stop()

    def test_quiet_hours_range_normal(self):
        """Test quiet hours in normal case (start < end)."""
        # Mock start=22 (10pm), end=8 (8am)
        # This wraps midnight, so 22-23 and 0-7 are quiet
        with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_START", 22):
            with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_END", 8):
                sched = CaretakerScheduler(self.state)
                # At hour 23, should be quiet
                with patch("caretaker_scheduler.datetime") as mock_dt:
                    mock_dt.now.return_value.hour = 23
                    self.assertTrue(sched._is_quiet_hours())

    def test_quiet_hours_outside_range(self):
        """Test that jobs fire outside quiet hours."""
        with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_START", 22):
            with patch("caretaker_scheduler.CARETAKER_QUIET_HOURS_END", 8):
                sched = CaretakerScheduler(self.state)
                # At hour 12 (noon), should NOT be quiet
                with patch("caretaker_scheduler.datetime") as mock_dt:
                    mock_dt.now.return_value.hour = 12
                    self.assertFalse(sched._is_quiet_hours())


if __name__ == "__main__":
    unittest.main()
