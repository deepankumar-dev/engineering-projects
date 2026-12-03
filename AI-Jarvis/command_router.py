"""CommandRouter: Routes transcribed commands to appropriate handlers."""

from abc import ABC, abstractmethod
from typing import List


class CommandHandler(ABC):
    """Abstract base class for command handlers."""

    @abstractmethod
    def can_handle(self, text: str) -> bool:
        """Check if this handler can handle the given command.

        Args:
            text: The transcribed command text (lowercase).

        Returns:
            True if this handler can handle the command, False otherwise.
        """
        pass

    @abstractmethod
    def handle(self, text: str) -> str:
        """Execute the command and return a spoken response.

        Args:
            text: The transcribed command text (lowercase).

        Returns:
            A string to be spoken aloud as the response.
        """
        pass


class CommandRouter:
    """Routes transcribed commands to registered handlers."""

    def __init__(self) -> None:
        """Initialize the command router with an empty handler list."""
        self.handlers: List[CommandHandler] = []

    def register(self, handler: CommandHandler) -> None:
        """Register a command handler.

        Args:
            handler: An instance of a CommandHandler subclass.
        """
        self.handlers.append(handler)

    def route(self, text: str) -> str:
        """Route the command to the first handler that can handle it.

        Args:
            text: The transcribed command text (lowercase).

        Returns:
            A spoken response from the matched handler, or a fallback
            message if no handler matches.
        """
        for handler in self.handlers:
            if handler.can_handle(text):
                return handler.handle(text)

        return "I didn't understand that command. Try something else."
