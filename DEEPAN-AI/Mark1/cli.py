"""CLI entry point for Lakshiya voice assistant."""

import logging
import sys
from config import (
    LOG_FILE,
    LOG_LEVEL,
    VOICE_COMPANION_NAME,
    OLLAMA_BASE_URL,
    MODEL_NAME,
    SYSTEM_PROMPT,
    CARETAKER_ENABLED,
    CARETAKER_JOBS,
)
from companion_state import CompanionState
from tts import TextToSpeech
from stt import SpeechToText
from skills import IntentParser
from ollama_client import OllamaClient
from caretaker_store import CaretakerStore
from caretaker_scheduler import CaretakerScheduler

# Setup logging
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


class Lakshiya:
    """Main voice assistant."""

    def __init__(self):
        """Initialize Lakshiya components."""
        self.state = CompanionState()
        self.tts = TextToSpeech()
        self.stt = SpeechToText()
        self.parser = IntentParser()
        self.client = OllamaClient(OLLAMA_BASE_URL, MODEL_NAME, SYSTEM_PROMPT)
        self.store = CaretakerStore(state=self.state) if CARETAKER_ENABLED else None
        self.scheduler = CaretakerScheduler(self.state) if CARETAKER_ENABLED else None
        logger.info(f"Initialized {VOICE_COMPANION_NAME}")

    def one_shot(self) -> None:
        """One-shot mode: listen, respond, exit."""
        logger.info("One-shot mode: listening for 10 seconds...")
        self.tts.speak(f"Hi, I'm {VOICE_COMPANION_NAME}. What can I help you with?")

        text = self.stt.listen(timeout_secs=10.0)
        if text:
            logger.info(f"User said: {text}")
            self.state.add_message("user", text)

            try:
                messages = [{"role": "system", "content": SYSTEM_PROMPT}] + self.state.get_history()
                response = self.client.chat(messages)
                self.state.add_message("assistant", response)
                logger.info(f"Response: {response}")
                self.tts.speak(response)
            except RuntimeError as e:
                logger.error(f"Chat error: {e}")
                self.tts.speak("Sorry, I encountered an error. Please try again.")
        else:
            logger.warning("No speech detected")
            self.tts.speak("I didn't hear you. Please try again.")

    def _on_job_fired(self, job_name: str) -> None:
        """
        Callback when a scheduler job fires.

        Args:
            job_name: Name of the job.
        """
        # Stage 5 (nudges) would speak here; for now, just log
        msg = f"{VOICE_COMPANION_NAME}: Job '{job_name}' fired"
        logger.info(msg)
        # TODO: implement voice prompt / checkin flow (Stage 4)

    def daemon(self) -> None:
        """Daemon mode: persistent, with background scheduler (Stage 2)."""
        logger.info("Daemon mode started")
        self.tts.speak(f"{VOICE_COMPANION_NAME} daemon is running.")

        # Setup scheduler
        if self.scheduler and CARETAKER_ENABLED:
            # Register job callbacks
            for job_name in CARETAKER_JOBS:
                self.scheduler.register_callback(job_name, self._on_job_fired)

            # Add configured jobs
            for job_name, config in CARETAKER_JOBS.items():
                if config.get("enabled"):
                    time_parts = config["time"].split(":")
                    hour, minute = int(time_parts[0]), int(time_parts[1])
                    self.scheduler.add_daily_job(job_name, hour, minute)

            self.scheduler.start()
            logger.info("Caretaker scheduler started")

        # Main loop
        try:
            while True:
                user_input = input(f"{VOICE_COMPANION_NAME}: ").strip()
                if user_input.lower() in ("exit", "quit"):
                    break
                logger.debug(f"Text input: {user_input}")
        except KeyboardInterrupt:
            logger.info("Daemon interrupted")

        # Cleanup
        if self.scheduler:
            self.scheduler.stop()
        self.tts.speak("Goodbye!")


def main() -> None:
    """Main CLI entry point."""
    logger.info(f"Starting {VOICE_COMPANION_NAME}...")

    # Check Ollama connection
    assistant = Lakshiya()
    if not assistant.client.test_connection():
        logger.error(f"Could not reach Ollama at {OLLAMA_BASE_URL}")
        sys.exit(1)

    logger.info("✓ Connected to Ollama")

    # Parse command-line args
    if len(sys.argv) > 1:
        if sys.argv[1] == "daemon":
            assistant.daemon()
        elif sys.argv[1] == "one-shot":
            assistant.one_shot()
        else:
            print(f"Usage: python cli.py [one-shot|daemon]")
            sys.exit(1)
    else:
        assistant.one_shot()


if __name__ == "__main__":
    main()
