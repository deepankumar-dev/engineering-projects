"""Skill/intent registry and parsing."""

import logging
import re
from typing import Optional, Callable, Dict, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class IntentMatch:
    """Result of intent parsing."""

    intent_name: str
    confidence: float
    slots: Dict[str, str]
    raw_text: str


class IntentParser:
    """Parse voice input into intents and extract slots."""

    def __init__(self):
        """Initialize intent patterns."""
        self.patterns: Dict[str, Dict] = {}
        self._register_default_intents()

    def _register_default_intents(self) -> None:
        """Register common intents."""
        self.register_intent(
            "rating",
            r"(?:my rating|rate|score|i (?:give|rate) (?:it )?a?|number is).*?(\d)",
            {"number": 0},
        )
        self.register_intent(
            "yes_no",
            r"(?:yes|yeah|yep|yup|sure|ok|no|nope|nah)",
            {},
        )
        self.register_intent("help", r"(?:help|what can you do|tell me what)", {})
        self.register_intent("exit", r"(?:exit|quit|bye|goodbye)", {})

    def register_intent(
        self, intent_name: str, pattern: str, slots: Dict[str, int]
    ) -> None:
        """
        Register an intent pattern.

        Args:
            intent_name: Name of the intent.
            pattern: Regex pattern to match.
            slots: Dict mapping slot names to capture group indices.
        """
        self.patterns[intent_name] = {"pattern": re.compile(pattern, re.IGNORECASE), "slots": slots}
        logger.debug(f"Registered intent: {intent_name}")

    def parse(self, text: str, max_attempts: int = 3) -> Optional[IntentMatch]:
        """
        Parse text into an intent.

        Args:
            text: Input text to parse.
            max_attempts: Max retry attempts before giving up (for external retry logic).

        Returns:
            IntentMatch or None if no match found.
        """
        if not text:
            return None

        text = text.strip()
        for intent_name, config in self.patterns.items():
            match = config["pattern"].search(text)
            if match:
                slots = {}
                for slot_name, group_idx in config["slots"].items():
                    try:
                        slots[slot_name] = match.group(group_idx + 1)
                    except IndexError:
                        pass

                logger.debug(f"Matched intent: {intent_name}, slots: {slots}")
                return IntentMatch(
                    intent_name=intent_name,
                    confidence=0.8,
                    slots=slots,
                    raw_text=text,
                )

        return None

    def parse_with_retries(
        self, listen_fn: Callable, max_attempts: int = 3
    ) -> Optional[IntentMatch]:
        """
        Parse with error-aware retry loop.

        Args:
            listen_fn: Function that returns spoken text (stt.listen()).
            max_attempts: Number of attempts before giving up.

        Returns:
            IntentMatch or None after all retries exhausted.
        """
        for attempt in range(1, max_attempts + 1):
            logger.debug(f"Listen attempt {attempt}/{max_attempts}")
            text = listen_fn()

            if text:
                match = self.parse(text)
                if match:
                    return match
                logger.warning(f"Attempt {attempt}: No match for '{text}'")
            else:
                logger.warning(f"Attempt {attempt}: No speech detected")

        logger.warning(f"Failed to parse intent after {max_attempts} attempts")
        return None
