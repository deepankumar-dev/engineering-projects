"""Thread-safe companion state management."""

import threading
from typing import Dict, List, Any
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class CompanionState:
    """Thread-safe state container for Lakshiya."""

    is_listening: bool = False
    is_speaking: bool = False
    last_interaction: datetime = field(default_factory=datetime.now)
    conversation_memory: List[Dict[str, str]] = field(default_factory=list)
    user_prefs: Dict[str, Any] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add_message(self, role: str, content: str) -> None:
        """Add message to conversation memory (thread-safe)."""
        with self._lock:
            self.conversation_memory.append({"role": role, "content": content})
            self.last_interaction = datetime.now()

    def get_history(self) -> List[Dict[str, str]]:
        """Get full conversation history (thread-safe)."""
        with self._lock:
            return self.conversation_memory.copy()

    def clear_history(self) -> None:
        """Clear conversation history (thread-safe)."""
        with self._lock:
            self.conversation_memory.clear()

    def set_state(self, listening: bool = None, speaking: bool = None) -> None:
        """Update listening/speaking state (thread-safe)."""
        with self._lock:
            if listening is not None:
                self.is_listening = listening
            if speaking is not None:
                self.is_speaking = speaking

    def get_state(self) -> tuple[bool, bool]:
        """Get current listening/speaking state (thread-safe)."""
        with self._lock:
            return (self.is_listening, self.is_speaking)

    def set_pref(self, key: str, value: Any) -> None:
        """Set user preference (thread-safe)."""
        with self._lock:
            self.user_prefs[key] = value

    def get_pref(self, key: str, default: Any = None) -> Any:
        """Get user preference (thread-safe)."""
        with self._lock:
            return self.user_prefs.get(key, default)
