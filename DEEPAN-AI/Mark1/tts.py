"""Text-to-speech output handler."""

import logging
import pyttsx3
from typing import Optional

logger = logging.getLogger(__name__)


class TextToSpeech:
    """Local TTS using pyttsx3 (supports SAPI5 on Windows, espeak on Linux)."""

    def __init__(self, rate: int = 150, volume: float = 0.9):
        """
        Initialize TTS engine.

        Args:
            rate: Speech rate in words per minute (default 150).
            volume: Volume level 0.0-1.0 (default 0.9).
        """
        try:
            self.engine = pyttsx3.init()
            self.engine.setProperty("rate", rate)
            self.engine.setProperty("volume", volume)
            logger.info(f"TTS initialized: rate={rate}, volume={volume}")
        except Exception as e:
            logger.error(f"Failed to initialize TTS: {e}")
            self.engine = None

    def speak(self, text: str) -> bool:
        """
        Speak text aloud.

        Args:
            text: Text to speak.

        Returns:
            True if successful, False otherwise.
        """
        if not self.engine:
            logger.error("TTS engine not available")
            return False

        if not text:
            return False

        try:
            logger.debug(f"Speaking: {text[:50]}...")
            self.engine.say(text)
            self.engine.runAndWait()
            return True
        except Exception as e:
            logger.error(f"TTS error: {e}")
            return False

    def stop(self) -> None:
        """Stop any ongoing speech."""
        if self.engine:
            try:
                self.engine.stop()
            except Exception as e:
                logger.error(f"Error stopping TTS: {e}")
