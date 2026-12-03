"""Configuration constants for Deepan AI Mark III."""

OLLAMA_BASE_URL = "http://localhost:11434"
MODEL_NAME = "llama3"
SYSTEM_PROMPT = (
    "You are Jarvis, a helpful local AI assistant. You provide clear, concise, "
    "and thoughtful responses. You are running locally on the user's machine "
    "with no external API calls."
)

# Mark II: Retry and timeout configuration
MAX_RETRIES = 3
INITIAL_BACKOFF_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 60

# Mark III: Vision model configuration
VISION_MODEL_NAME = "llava"
VISION_SYSTEM_PROMPT = (
    "You are Jarvis, a helpful AI assistant with vision capabilities. "
    "You can analyze images and screenshots to answer questions about what you see. "
    "Provide clear, detailed, and accurate descriptions. You are running locally "
    "with no external API calls."
)
