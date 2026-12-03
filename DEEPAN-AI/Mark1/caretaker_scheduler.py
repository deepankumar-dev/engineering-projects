"""Background scheduler for wellbeing check-ins (Stage 2)."""

import logging
import threading
from datetime import datetime
from typing import Optional, Callable, Dict, List
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from companion_state import CompanionState
from config import CARETAKER_QUIET_HOURS_START, CARETAKER_QUIET_HOURS_END

logger = logging.getLogger(__name__)


class CaretakerScheduler:
    """Background scheduler for wellbeing events."""

    def __init__(self, state: CompanionState):
        """
        Initialize scheduler.

        Args:
            state: Shared companion state for thread-safe callbacks.
        """
        self.state = state
        self.scheduler = BackgroundScheduler()
        self.jobs_config: Dict[str, Dict] = {}
        self.is_enabled = True
        self._job_callbacks: Dict[str, Callable] = {}

    def register_callback(self, job_name: str, callback: Callable) -> None:
        """
        Register a callback for a job.

        Args:
            job_name: Name of the job (e.g., 'morning_checkin').
            callback: Async function(job_name: str) that fires when job triggers.
        """
        self._job_callbacks[job_name] = callback
        logger.debug(f"Registered callback for job: {job_name}")

    def add_daily_job(
        self, job_name: str, hour: int, minute: int = 0, enabled: bool = True
    ) -> None:
        """
        Add a daily time-based job.

        Args:
            job_name: Unique job name.
            hour: Hour (0-23).
            minute: Minute (0-59).
            enabled: Whether to add as active.
        """
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError(f"Invalid time: {hour}:{minute:02d}")

        if job_name in self.jobs_config:
            logger.warning(f"Job '{job_name}' already exists, skipping")
            return

        self.jobs_config[job_name] = {
            "type": "daily",
            "hour": hour,
            "minute": minute,
            "enabled": enabled,
        }

        if enabled:
            self.scheduler.add_job(
                self._job_wrapper,
                CronTrigger(hour=hour, minute=minute),
                id=job_name,
                args=[job_name],
                name=job_name,
            )
            logger.info(f"Added daily job '{job_name}' at {hour:02d}:{minute:02d}")

    def add_interval_job(
        self, job_name: str, minutes: int = 45, enabled: bool = True
    ) -> None:
        """
        Add an interval-based job.

        Args:
            job_name: Unique job name.
            minutes: Interval in minutes.
            enabled: Whether to add as active.
        """
        if minutes <= 0:
            raise ValueError(f"Interval must be > 0, got {minutes}")

        if job_name in self.jobs_config:
            logger.warning(f"Job '{job_name}' already exists, skipping")
            return

        self.jobs_config[job_name] = {
            "type": "interval",
            "minutes": minutes,
            "enabled": enabled,
        }

        if enabled:
            self.scheduler.add_job(
                self._job_wrapper,
                IntervalTrigger(minutes=minutes),
                id=job_name,
                args=[job_name],
                name=job_name,
            )
            logger.info(f"Added interval job '{job_name}' every {minutes} minutes")

    def _is_quiet_hours(self) -> bool:
        """Check if currently in quiet hours."""
        now_hour = datetime.now().hour
        start, end = CARETAKER_QUIET_HOURS_START, CARETAKER_QUIET_HOURS_END

        if start < end:
            # Normal case: quiet hours do not wrap midnight (e.g., 10pm-6am is invalid)
            return start <= now_hour < end
        else:
            # Wraps midnight: quiet hours are start <= hour OR hour < end
            return now_hour >= start or now_hour < end

    def _job_wrapper(self, job_name: str) -> None:
        """
        Wrapper for job execution (checks quiet hours, runs callback).

        Args:
            job_name: Name of the job.
        """
        if not self.is_enabled:
            logger.debug(f"Scheduler disabled, skipping job '{job_name}'")
            return

        if self._is_quiet_hours():
            logger.debug(f"Job '{job_name}' suppressed (quiet hours)")
            return

        logger.info(f"Job '{job_name}' fired at {datetime.now().isoformat()}")

        callback = self._job_callbacks.get(job_name)
        if callback:
            try:
                callback(job_name)
            except Exception as e:
                logger.error(f"Job '{job_name}' callback error: {e}")
        else:
            logger.warning(f"No callback registered for job '{job_name}'")

    def start(self) -> None:
        """Start the scheduler."""
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("Caretaker scheduler started")

    def stop(self) -> None:
        """Stop the scheduler."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)
            logger.info("Caretaker scheduler stopped")

    def pause(self) -> None:
        """Pause all jobs (pause scheduler, don't remove jobs)."""
        self.is_enabled = False
        logger.info("Caretaker scheduler paused")

    def resume(self) -> None:
        """Resume all jobs."""
        self.is_enabled = True
        logger.info("Caretaker scheduler resumed")

    def snooze_job(self, job_name: str, minutes: int = 15) -> None:
        """
        Snooze a job by rescheduling it N minutes from now.

        Args:
            job_name: Job to snooze.
            minutes: Snooze duration.
        """
        job = self.scheduler.get_job(job_name)
        if not job:
            logger.warning(f"Job '{job_name}' not found")
            return

        logger.info(f"Job '{job_name}' snoozed for {minutes} minutes")
        # Remove and re-add with new trigger
        self.scheduler.remove_job(job_name)

        # Re-add with interval trigger
        self.scheduler.add_job(
            self._job_wrapper,
            IntervalTrigger(minutes=minutes),
            id=job_name,
            args=[job_name],
            name=job_name,
            replace_existing=True,
        )

    def get_next_job_time(self, job_name: str) -> Optional[datetime]:
        """
        Get next scheduled time for a job.

        Args:
            job_name: Job to check.

        Returns:
            Next execution datetime or None.
        """
        job = self.scheduler.get_job(job_name)
        return job.next_run_time if job else None

    def list_jobs(self) -> List[Dict]:
        """
        List all scheduled jobs.

        Returns:
            List of job dicts with name, next_run_time, etc.
        """
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append(
                {
                    "name": job.name,
                    "next_run_time": job.next_run_time.isoformat() if job.next_run_time else None,
                    "enabled": self.is_enabled,
                }
            )
        return jobs
