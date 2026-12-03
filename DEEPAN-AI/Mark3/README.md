# Deepan AI Mark III — Local-First Chat with Streaming, Error Recovery, and Vision

An evolution of Mark II: the same zero-API-key terminal chat assistant, now with **vision capabilities** to analyze and understand screenshots.

## What's New in Mark III

### **Vision-Based Input** ✨
Deepan AI can now see and understand your screen. Ask questions about what's displayed:
- **"Look at my screen"** — Analyzes your current screen and describes what it sees.
- **"/vision <question>"** — Asks a specific question about your screen content.

Examples:
```
You: look at my screen
[vision] Capturing screen...
[vision] Screen captured. Sending to vision model...
Assistant (vision): I can see a Python code editor with... [detailed description]

You: /vision What programming language is this code in?
[vision] Capturing screen...
Assistant (vision): This is Python code...
```

### Mark II Features (Preserved)
- **Streaming Responses**: Token-by-token output for interactive feel.
- **Automated Error Recovery**: 3 retries with 1s → 2s → 4s backoff for transient failures.
- **Graceful Degradation**: Clear error messages instead of crashes; program stays running.

---

## Prerequisites

- **Ollama**: Download from [ollama.ai](https://ollama.ai) and install.
- **Python 3.8+**: Required to run the assistant.
- **Text Model**: Default `llama3` (or configure a different one in `config.py`).
- **Vision Model**: `llava` (required for screen analysis) — install separately.

## Setup

### 1. Install Ollama and Pull Models

```bash
# Download and install Ollama from https://ollama.ai

# Pull the default text model
ollama pull llama3

# Pull the vision model for screen analysis
ollama pull llava
```

### 2. Start the Ollama Server

In a terminal, start the Ollama server:

```bash
ollama serve
```

**Keep this terminal running** — the assistant needs it for inference.

### 3. Install Python Dependencies

```bash
pip install -r requirements.txt
```

This installs: `requests`, `mss` (screen capture), `Pillow` (image encoding).

### 4. Run the Assistant

```bash
python main.py
```

Expected output:
```
Starting Deepan AI (Mark III)...
✓ Connected to Ollama (llama3)
Type 'exit' or 'quit' to leave, 'clear' to reset memory.
Vision commands:
  - Type 'look at my screen' to analyze what's on your screen.
  - Type '/vision <question>' to ask about your screen.
[DEBUG] Type 'retry-test' to demo retry behavior.

You:
```

---

## Usage

### Text Chat (Mark I/II Feature)

Type any question and press Enter:

```
You: What is machine learning?
Assistant: Machine learning is a subset of artificial intelligence...
(response streams in real-time)

You:
```

The assistant maintains full conversation memory across turns.

### Vision Chat (Mark III Feature)

#### Command 1: "look at my screen"
Captures your current screen and asks the vision model to describe what it sees:

```
You: look at my screen
[vision] Capturing screen...
[vision] Screen captured. Sending to vision model...
Assistant (vision): I can see a desktop with... [detailed visual description]

You:
```

#### Command 2: "/vision <question>"
Captures your screen and asks a specific question about it:

```
You: /vision What files are open in the file manager?
[vision] Capturing screen...
Assistant (vision): I can see the file manager showing the following files:
- project.py
- config.json
- data.csv
...

You:
```

#### How Vision Works Internally
1. **Capture**: Takes a screenshot of your primary display.
2. **Encode**: Converts the image to base64-encoded PNG.
3. **Query**: Sends it to `llava` (vision model) with your question.
4. **Respond**: Model analyzes and responds with what it sees.
5. **Memory**: Text-only summary is saved (raw image not stored in memory).

### Special Commands

| Command | Purpose |
|---------|---------|
| `clear` | Reset conversation memory (start fresh) |
| `exit` / `quit` | End the program |
| `look at my screen` | Vision: capture and analyze your screen |
| `/vision <question>` | Vision: ask about your screen |
| `retry-test` | [DEBUG] Demo retry behavior with backoff |
| Ctrl+C | Interrupt (exits cleanly) |

---

## Configuration

Edit `config.py` to customize:

```python
# Text model
OLLAMA_BASE_URL = "http://localhost:11434"
MODEL_NAME = "llama3"
SYSTEM_PROMPT = "..."

# Vision model
VISION_MODEL_NAME = "llava"
VISION_SYSTEM_PROMPT = "..."

# Retry configuration (Mark II)
MAX_RETRIES = 3
INITIAL_BACKOFF_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 60
```

### Using Different Models

To use a different text model:
```bash
ollama pull mistral
# Then set MODEL_NAME = "mistral" in config.py
```

To use a different vision model:
```bash
ollama pull bakllava  # or another vision model
# Then set VISION_MODEL_NAME = "bakllava" in config.py
```

Available vision models: `llava`, `bakllava`, `orca-mini`, `yi-34b` (check Ollama model list).

---

## Architecture

### File Structure

```
deepan_ai_mark3/
├── main.py              # Chat loop + vision commands
├── ollama_client.py     # HTTP client + retry + streaming + vision
├── conversation.py      # Chat history (unchanged from Mark I)
├── screen_capture.py    # Screen capture & encoding (NEW)
├── retry_policy.py      # Retry logic with backoff (from Mark II)
├── config.py            # Configuration (extended for vision)
├── requirements.txt     # Dependencies (+ mss, Pillow)
└── README.md            # This file
```

### Key Design Principles

- **Modular**: Vision (screen_capture.py) is independent; can be tested/debugged separately.
- **Backward compatible**: All Mark I/II methods unchanged; vision is opt-in via commands.
- **Memory-efficient**: Images not stored in conversation history; only text summaries kept.
- **Fail-safe**: Vision errors don't crash the program; clear messages guide the user.
- **Reusable retry logic**: Retry policy used for both text and vision calls.

---

## Backward Compatibility with Mark I/II

### Public API — ALL UNCHANGED ✅

```
OllamaClient methods:
  ✅ __init__(base_url, model, system_prompt) — UNCHANGED
  ✅ test_connection() -> bool — UNCHANGED  
  ✅ chat(messages) -> str — UNCHANGED (still works, includes retries)
  ✅ chat_stream(messages) -> Iterator[str] — UNCHANGED (from Mark II)

ConversationMemory methods:
  ✅ __init__(), add_user_message(), add_assistant_message(), get_history(), clear() — ALL UNCHANGED

main() entry point:
  ✅ Same function signature and behavior (text chat works identically)
```

**Conclusion**: Mark I and Mark II code runs on Mark III with zero modifications.

---

## Mark III Additions

### New Public Methods
- **`OllamaClient.chat_with_image(messages, image_base64) -> str`**: Send image + question to vision model.

### New Classes
- **`ScreenCapture`**: Captures screen and encodes as base64 PNG.
  - `__init__()` — Initializes (checks dependencies).
  - `capture() -> str` — Returns base64-encoded screenshot.
  - `capture_to_file(file_path)` — Saves screenshot to PNG (for testing).

### New Commands in main.py
- **`look at my screen`** — Vision query without explicit question.
- **`/vision <question>`** — Vision query with specific question.

---

## Platform-Specific Caveats

### Linux
- **Display requirement**: Requires X11 or Wayland display server.
- **DISPLAY env var**: May need to set `DISPLAY=:0` if running headless.
- **Multi-monitor**: Captures primary display (monitor 1 in mss) only.
- **Permissions**: No special permissions needed (not restricted like macOS).

### macOS
- **Accessibility permissions**: May prompt "Deepan AI would like to access your screen."
  - Grant access: **System Preferences > Security & Privacy > Screen Recording > Check your Terminal/Python**.
- **Multi-monitor**: Captures primary display only.
- **Retina displays**: mss handles scaling automatically.

### Windows
- **Multi-monitor**: Captures primary display only (use `/vision` or config to specify if needed).
- **Permissions**: No special permissions needed.
- **Display scaling**: Handled automatically by mss.

### Capture Failures

If screen capture fails:
```
ERROR: Failed to capture screen: ScreenCaptureError: [details]
```

**Common causes**:
- No display available (running headless).
- Missing `mss` or `Pillow` dependency.
- Insufficient permissions (macOS accessibility).

**Fix**:
```bash
# Reinstall dependencies
pip install mss Pillow --upgrade

# On macOS, grant accessibility permissions via System Preferences
```

---

## Troubleshooting

### "Vision model not found"
```
ERROR: Vision model 'llava' not found. Install it with: ollama pull llava
```
**Fix**: Pull the vision model:
```bash
ollama pull llava
```

### "Could not reach Ollama"
Make sure the Ollama server is running:
```bash
ollama serve
```

### Vision capture fails silently
Check if your display is accessible:
- **Linux**: Verify `DISPLAY` env var is set (e.g., `:0`).
- **macOS**: Grant accessibility permissions (System Preferences > Security & Privacy).
- **Windows**: Ensure display is not locked.

### Vision model response is slow
Vision models (llava) are larger than text models. If responses are slow:
- Check CPU/GPU usage.
- Try a smaller model: `ollama pull bakllava` (smaller variant of llava).
- Ensure Ollama has sufficient VRAM/system memory.

---

## Comparing Mark I, II, and III

| Feature | Mark I | Mark II | Mark III |
|---------|--------|---------|----------|
| Text chat | ✅ | ✅ | ✅ |
| Streaming responses | ❌ | ✅ | ✅ |
| Error recovery (retry) | ❌ | ✅ | ✅ |
| Vision/Screen analysis | ❌ | ❌ | ✅ |
| Graceful degradation | ❌ | ✅ | ✅ |
| Backward compatible with Mark I | N/A | ✅ | ✅ |
| Backward compatible with Mark II | N/A | N/A | ✅ |
| Dependencies | requests | requests | requests, mss, Pillow |

---

## Example Session

```
Starting Deepan AI (Mark III)...
✓ Connected to Ollama (llama3)

You: hello
Assistant: Hello! How can I help you today?

You: what is happening on my screen?
[vision] Capturing screen...
[vision] Screen captured. Sending to vision model...
Assistant (vision): I can see a terminal window with Python code visible. The terminal 
shows a file explorer in the background. The code appears to be a Python script with 
imports and function definitions...

You: /vision what programming language is this?
[vision] Capturing screen...
Assistant (vision): This is Python code. I can see Python-specific syntax including:
- import statements at the top
- def for function definitions
- Python-style comments with #
...

You: clear
(Conversation memory cleared.)

You: exit
Goodbye!
```

---

## License

Local use. No warranty. No external calls home.

---

## What's Next (Future Marks)

- **Mark IV**: Persistent storage, multi-session management, conversation history export.
- **Mark V**: Web UI, API server for remote access, dashboard.
- **Mark VI**: Advanced vision (OCR, object detection), document analysis.

All can be built on top of Mark III while maintaining backward compatibility.
