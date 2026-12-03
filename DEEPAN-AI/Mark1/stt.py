"""Speech-to-text input handler using Vosk."""

import logging
import json
from typing import Optional
from vosk import Model, KaldiRecognizer
import pyaudio

logger = logging.getLogger(__name__)


class SpeechToText:
    """Local STT using Vosk (small, offline models)."""

    def __init__(self, sample_rate: int = 16000, model_path: Optional[str] = None):
        """
        Initialize STT engine.

        Args:
            sample_rate: Audio sample rate (default 16000 Hz).
            model_path: Path to Vosk model (auto-detect if None).
        """
        self.sample_rate = sample_rate
        self.chunk_size = 4096
        self.audio = None
        self.model = None
        self.recognizer = None

        try:
            if model_path:
                self.model = Model(model_path)
            else:
                self.model = Model()  # Auto-detect
            self.recognizer = KaldiRecognizer(self.model, sample_rate)
            self.audio = pyaudio.PyAudio()
            logger.info(f"STT initialized: sample_rate={sample_rate}")
        except Exception as e:
            logger.error(f"Failed to initialize STT: {e}")
            self.model = None

    def listen(self, timeout_secs: float = 10.0) -> Optional[str]:
        """
        Listen for speech and return recognized text.

        Args:
            timeout_secs: Max seconds to listen (0 = indefinite).

        Returns:
            Recognized text or None if failed/timeout.
        """
        if not self.model or not self.audio:
            logger.error("STT engine not available")
            return None

        try:
            stream = self.audio.open(
                format=pyaudio.paFloat32,
                channels=1,
                rate=self.sample_rate,
                input=True,
                frames_per_buffer=self.chunk_size,
            )

            logger.debug("Listening...")
            result_text = None

            while True:
                data = stream.read(self.chunk_size, exception_on_overflow=False)
                if self.recognizer.AcceptWaveform(data):
                    result = json.loads(self.recognizer.Result())
                    if "result" in result:
                        result_text = " ".join([r["conf"] for r in result["result"]])
                        logger.debug(f"Recognized: {result_text}")
                        break
                else:
                    partial = json.loads(self.recognizer.PartialResult())
                    if "partial" in partial:
                        logger.debug(f"Partial: {partial['partial']}")

            stream.stop_stream()
            stream.close()
            return result_text if result_text else None

        except Exception as e:
            logger.error(f"STT error: {e}")
            return None

    def close(self) -> None:
        """Clean up audio resources."""
        if self.audio:
            try:
                self.audio.terminate()
            except Exception as e:
                logger.error(f"Error closing audio: {e}")
