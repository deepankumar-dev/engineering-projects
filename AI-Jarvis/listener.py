"""VoiceListener: Speech-to-text using Vosk (offline)."""

import json
import os
import sounddevice as sd
import vosk
from typing import Optional


class VoiceListener:
    """Handles audio recording and speech-to-text using Vosk."""

    def __init__(self, model_path: str = "models/vosk-model-small-en-us") -> None:
        """Initialize the Vosk speech recognizer.

        Args:
            model_path: Path to the Vosk model directory.

        Raises:
            FileNotFoundError: If the model directory doesn't exist.
            Exception: If Vosk model fails to initialize.
        """
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Vosk model not found at {model_path}\n"
                "Download the English model from: https://alphacephei.com/vosk/models\n"
                "Extract to the 'models/' directory."
            )

        try:
            self.model = vosk.Model(model_path)
        except Exception as e:
            raise Exception(f"Failed to load Vosk model: {e}")

        self.sample_rate = 16000

    def record_and_transcribe(self, duration: float = 5.0) -> str:
        """Record audio for the given duration and transcribe it.

        Args:
            duration: Recording duration in seconds (default 5.0).

        Returns:
            The transcribed text (lowercase, empty string if no speech detected).
        """
        try:
            recognizer = vosk.KaldiRecognizer(self.model, self.sample_rate)
            recognizer.SetWords("[\"unk\"]")

            audio_data = sd.rec(
                int(duration * self.sample_rate),
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
            )
            sd.wait()

            audio_int16 = (audio_data * 32767).astype("int16").tobytes()

            if recognizer.AcceptWaveform(audio_int16):
                result = json.loads(recognizer.Result())
            else:
                result = json.loads(recognizer.PartialResult())

            text = result.get("result", [])
            if text:
                return " ".join(text).lower()
            return ""

        except Exception as e:
            print(f"Error during transcription: {e}")
            return ""
