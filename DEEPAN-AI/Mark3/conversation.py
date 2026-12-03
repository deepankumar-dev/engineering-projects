"""Conversation memory management for chat history."""

from typing import List, Dict


class ConversationMemory:
    """
    Manages conversation history as a list of role/content message dictionaries.

    Stores messages in the format expected by Ollama's chat API:
    {role: "user" | "assistant", content: "..."}
    """

    def __init__(self) -> None:
        """Initialize empty conversation history."""
        self.messages: List[Dict[str, str]] = []

    def add_user_message(self, content: str) -> None:
        """
        Add a user message to history.

        Args:
            content: The user's message text.
        """
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str) -> None:
        """
        Add an assistant message to history.

        Args:
            content: The assistant's response text.
        """
        self.messages.append({"role": "assistant", "content": content})

    def get_history(self) -> List[Dict[str, str]]:
        """
        Get the full conversation history.

        Returns:
            List of {role, content} message dictionaries.
        """
        return self.messages

    def clear(self) -> None:
        """Clear all conversation history."""
        self.messages.clear()
