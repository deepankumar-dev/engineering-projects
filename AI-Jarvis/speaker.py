"""VoiceSpeaker: Text-to-speech wrapper using pyttsx3."""

import pyttsx3
from typing import Optional


class VoiceSpeaker:
    """Handles text-to-speech synthesis using pyttsx3 (offline)."""

    def __init__(self, rate: int = 150, volume: float = 0.9) -> None:
        """Initialize the TTS engine.

        Args:
            rate: Speech rate in words per minute (default 150).
            volume: Speech volume 0.0-1.0 (default 0.9).
        """
        self.engine = pyttsx3.init()
        self.engine.setProperty("rate", rate)
        self.engine.setProperty("volume", volume)

    def speak(self, text: str) -> None:
        """Speak the given text aloud.

        Args:
            text: The text to speak.
        """
        self.engine.say(text)
        self.engine.runAndWait()

    def set_rate(self, rate: int) -> None:
        """Set the speech rate.

        Args:
            rate: Speech rate in words per minute.
        """
        self.engine.setProperty("rate", rate)

    def set_volume(self, volume: float) -> None:
        """Set the speech volume.

        Args:
            volume: Volume level 0.0-1.0.
        """
        self.engine.setProperty("volume", volume)
