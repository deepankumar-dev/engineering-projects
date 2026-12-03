"""FileReaderHandler: Reads text files aloud."""

import os
import re
from command_router import CommandHandler


class FileReaderHandler(CommandHandler):
    """Handles voice commands to read text files aloud."""

    def __init__(self, notes_dir: str = "notes") -> None:
        """Initialize the file reader handler.

        Args:
            notes_dir: Directory containing note files (default 'notes').
        """
        self.notes_dir = notes_dir

    def can_handle(self, text: str) -> bool:
        """Check if the command is a file read request.

        Args:
            text: The transcribed command (lowercase).

        Returns:
            True if the command contains 'read'.
        """
        return "read" in text

    def handle(self, text: str) -> str:
        """Read and return the contents of a text file.

        Supports:
        - "read my notes" -> reads 'notes/notes.txt'
        - "read [filename]" -> reads 'notes/[filename].txt'

        Args:
            text: The transcribed command (lowercase).

        Returns:
            The file contents, or an error message.
        """
        # Check if asking for "my notes"
        if "my notes" in text:
            filename = "notes.txt"
        else:
            # Extract filename after "read"
            match = re.search(r"read\s+(?:my\s+)?(?:the\s+)?(.+?)(?:\s+file)?$", text)
            if match:
                filename = match.group(1).strip() + ".txt"
            else:
                return "I couldn't identify which file to read"

        file_path = os.path.join(self.notes_dir, filename)

        if not os.path.exists(file_path):
            return f"File {filename} not found in {self.notes_dir}"

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()

            if not content:
                return f"The file {filename} is empty"

            return content

        except Exception as e:
            return f"Error reading {filename}: {e}"
