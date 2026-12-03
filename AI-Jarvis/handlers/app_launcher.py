"""AppLauncherHandler: Opens common applications by voice command."""

import subprocess
import sys
from command_router import CommandHandler


class AppLauncherHandler(CommandHandler):
    """Handles voice commands to launch common applications."""

    def __init__(self) -> None:
        """Initialize the app launcher handler."""
        self.apps = {
            "notepad": ("notepad.exe", "notepad"),
            "calculator": ("calc.exe", "calculator"),
            "browser": ("start https://www.google.com", "browser"),
            "explorer": ("explorer.exe", "file explorer"),
            "chrome": ("chrome", "chrome browser"),
            "firefox": ("firefox", "firefox browser"),
        }

    def can_handle(self, text: str) -> bool:
        """Check if the command is to launch an app.

        Args:
            text: The transcribed command (lowercase).

        Returns:
            True if the command contains 'open' or 'launch' with an app name.
        """
        for app_name in self.apps.keys():
            if ("open" in text or "launch" in text) and app_name in text:
                return True
        return False

    def handle(self, text: str) -> str:
        """Launch the requested application.

        Args:
            text: The transcribed command (lowercase).

        Returns:
            A spoken confirmation message.
        """
        for app_name, (cmd, display_name) in self.apps.items():
            if app_name in text:
                try:
                    if sys.platform == "win32" and app_name == "browser":
                        subprocess.Popen(cmd, shell=True)
                    else:
                        subprocess.Popen(cmd, shell=True)
                    return f"Opening {display_name}"
                except Exception as e:
                    return f"Failed to open {display_name}: {e}"

        return "Could not identify which application to open"
