"""Configuration for Lakshiya voice assistant."""

# Ollama
OLLAMA_BASE_URL = "http://localhost:11434"
MODEL_NAME = "phi3:mini"
SYSTEM_PROMPT = (
    "You are Lakshiya, a local, privacy-first voice assistant. "
    "You provide clear, concise responses. Keep answers brief for voice output. "
    "Running locally with no external API calls."
)

# Voice
VOICE_COMPANION_NAME = "Lakshiya"
VOSK_MODEL_PATH = None  # Auto-detect or set explicit path
AUDIO_SAMPLE_RATE = 16000
AUDIO_CHUNK_SIZE = 4096

# Logging
LOG_FILE = "lakshiya.log"
LOG_LEVEL = "INFO"

# Daemon mode
DAEMON_CHECK_INTERVAL_SECS = 0.5

# Caretaker settings (Stage 1-2)
CARETAKER_ENABLED = True
CARETAKER_QUIET_HOURS_START = 22  # 10 PM
CARETAKER_QUIET_HOURS_END = 8     # 8 AM
CARETAKER_JOBS = {
    "morning_checkin": {"time": "08:00", "enabled": True},
    "evening_reflection": {"time": "20:00", "enabled": True},
}
