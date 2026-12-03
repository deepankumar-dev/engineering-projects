"""ReminderHandler: Sets reminders using background timers."""

import re
import threading
from typing import Optional, Callable
from command_router import CommandHandler


class ReminderHandler(CommandHandler):
    """Handles voice commands to set reminders."""

    def __init__(self, speaker_callback: Callable[[str], None]) -> None:
        """Initialize the reminder handler.

        Args:
            speaker_callback: A function to call for speaking reminders aloud.
        """
        self.speaker_callback = speaker_callback
        self.timers: list[threading.Timer] = []

    def can_handle(self, text: str) -> bool:
        """Check if the command is a reminder request.

        Args:
            text: The transcribed command (lowercase).

        Returns:
            True if the command contains 'remind'.
        """
        return "remind" in text

    def handle(self, text: str) -> str:
        """Parse reminder request and set a timer.

        This uses simple pattern matching (regex) to extract task and delay.
        Limitations: Works with numeric minute/second delays; complex
        date/time expressions are not supported.

        Args:
            text: The transcribed command (lowercase).

        Returns:
            A spoken confirmation message.
        """
        task, delay_seconds = self._parse_reminder(text)

        if task and delay_seconds > 0:
            timer = threading.Timer(
                delay_seconds, self._fire_reminder, args=[task]
            )
            timer.daemon = True
            timer.start()
            self.timers.append(timer)

            minutes = delay_seconds // 60
            seconds = delay_seconds % 60
            time_str = f"{minutes} minute{'s' if minutes != 1 else ''}"
            if seconds > 0:
                time_str += f" and {seconds} second{'s' if seconds != 1 else ''}"

            return f"Reminder set: {task} in {time_str}"

        return "I didn't understand the reminder format. Try 'remind me to call the client in 10 minutes'"

    def _parse_reminder(self, text: str) -> tuple[Optional[str], int]:
        """Parse reminder text to extract task and delay.

        Args:
            text: The transcribed command (lowercase).

        Returns:
            A tuple of (task_text, delay_in_seconds). Returns (None, 0)
            if parsing fails.
        """
        # Pattern: "remind me to <task> in <number> <minutes|seconds>"
        pattern = r"remind\s+(?:me\s+)?(?:to\s+)?(.+?)\s+in\s+(\d+)\s+(minute|second)s?"
        match = re.search(pattern, text)

        if match:
            task = match.group(1).strip()
            number = int(match.group(2))
            unit = match.group(3).lower()

            delay_seconds = number * 60 if unit == "minute" else number
            return task, delay_seconds

        return None, 0

    def _fire_reminder(self, task: str) -> None:
        """Fire a reminder by speaking it aloud.

        Args:
            task: The reminder task text.
        """
        message = f"Reminder: {task}"
        self.speaker_callback(message)

    def cancel_all(self) -> None:
        """Cancel all pending reminders."""
        for timer in self.timers:
            timer.cancel()
        self.timers.clear()
