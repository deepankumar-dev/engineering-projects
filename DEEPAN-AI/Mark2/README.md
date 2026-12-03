# Deepan AI Mark II — Local-First Chat with Streaming & Error Recovery

An evolution of Mark I: the same zero-API-key terminal chat assistant, now with **automated error recovery** and **streaming responses** for a live-typing feel.

## What's New in Mark II

### 1. **Streaming Responses**
Responses now stream token-by-token to the terminal as they arrive, creating a natural "live typing" effect instead of waiting for the full response.

### 2. **Automated Error Recovery**
Built-in retry logic with exponential backoff handles transient failures gracefully:
- **Retryable failures** (connection timeouts, 5xx server errors): automatic retry with 1s → 2s → 4s delays.
- **Non-retryable failures** (bad requests, model not found): fail fast with a clear error message.
- Each retry attempt is logged to the console so you can observe the behavior.

### 3. **Graceful Degradation**
If the assistant fails after all retry attempts, instead of crashing, you'll see a helpful message:
```
ERROR: Assistant is unavailable after several attempts — check that Ollama is running.
```
You can then try your next input without restarting the program.

## Prerequisites

- **Ollama**: Download from [ollama.ai](https://ollama.ai) and install.
- **Python 3.8+**: Required to run the assistant.

## Setup

### 1. Install Ollama and Pull a Model

```bash
# Download and install Ollama from https://ollama.ai

# Then pull a model (e.g., llama3):
ollama pull llama3
```

### 2. Start the Ollama Server

In a terminal, start the Ollama server:

```bash
ollama serve
```

This will start the inference server on `http://localhost:11434` (the default).  
**Keep this terminal running** — the assistant needs it to process requests.

### 3. Install Python Dependencies

In the project directory, install the required packages:

```bash
pip install -r requirements.txt
```

Currently, only `requests` is required.

### 4. Run the Assistant

```bash
python main.py
```

You should see:
```
Starting Deepan AI (Mark II)...
✓ Connected to Ollama (llama3)
Type 'exit' or 'quit' to leave, 'clear' to reset memory.
[DEBUG] Type 'retry-test' to demo retry behavior.

You:
```

## Usage

### Basic Chat

Type your message and press Enter. The assistant's response streams in real-time:

```
You: Hello, what is machine learning?
Assistant: Machine learning is a subset of artificial intelligence that focuses on...
(response continues to stream)

You:
```

The assistant maintains full conversation memory across turns—it remembers what you've said.

### Special Commands

- **`clear`** — Reset conversation memory (starts fresh without exiting).
- **`exit` or `quit`** — End the program.
- **`retry-test`** — [DEBUG] Demo the retry behavior by temporarily pointing at an unreachable port and showing backoff attempts.
- **Ctrl+C** — Interrupt (also exits cleanly).

### Observing Retry Behavior

When Ollama is unavailable or a transient error occurs, you'll see retry attempts logged:

```
[retry] Attempt 1 failed: ConnectionError. Retrying in 1.0s...
[retry] Attempt 2 failed: ConnectionError. Retrying in 2.0s...
[retry] Attempt 3 failed: ConnectionError. Retrying in 4.0s...
ERROR: Assistant is unavailable after several attempts — check that Ollama is running.
```

To trigger this manually (for testing), use the `retry-test` command:

```
You: retry-test
[DEBUG] Starting retry-test demo...
[DEBUG] Temporarily pointing at http://localhost:59999 (unreachable).
[DEBUG] Expect 3 retry attempts with 1s -> 2s -> 4s backoff.

[retry] Attempt 1 failed: ConnectionError. Retrying in 1.0s...
[retry] Attempt 2 failed: ConnectionError. Retrying in 2.0s...
[retry] Attempt 3 failed: ConnectionError. Retrying in 4.0s...

[DEBUG] Demo concluded with expected failure: Could not reach Ollama — ...
[DEBUG] Restored original endpoint.

You:
```

### Configuration

Edit `config.py` to customize:

```python
OLLAMA_BASE_URL = "http://localhost:11434"  # Ollama server address
MODEL_NAME = "llama3"                       # Model to use
SYSTEM_PROMPT = "..."                       # Assistant personality

# Mark II: Retry configuration
MAX_RETRIES = 3
INITIAL_BACKOFF_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 60
```

To use a different model:

```bash
ollama pull mistral
```

Then change `MODEL_NAME = "mistral"` in `config.py`.

## Architecture

### File Structure

```
deepan_ai_mark2/
├── main.py              # Entry point & chat loop (updated for streaming)
├── ollama_client.py     # OllamaClient: HTTP calls + retry logic + streaming
├── conversation.py      # ConversationMemory: chat history (unchanged from Mark I)
├── retry_policy.py      # RetryPolicy: exponential backoff logic (NEW in Mark II)
├── config.py            # Constants + Mark II retry config
├── requirements.txt     # Python dependencies
└── README.md            # This file
```

### Key Design Principles

- **Backward compatible**: Original `chat()` method retained; non-streaming callers still work.
- **Modular retry logic**: `RetryPolicy` is separate, testable, and reusable.
- **Visible retry behavior**: Each retry is logged so users can observe recovery in action.
- **Fail-fast on client errors**: 4xx responses don't retry—they fail immediately with clear messages.
- **Streaming by default**: `main.py` now uses `chat_stream()` for a modern UX.
- **Mark I integrity**: `ConversationMemory` and module boundaries unchanged.

## Backward Compatibility with Mark I

Mark II **preserves Mark I's public API**:
- `OllamaClient.chat(messages)` still exists and works (now with retry logic).
- `OllamaClient.test_connection()` unchanged.
- `ConversationMemory` unchanged.

Existing code calling Mark I's `chat()` method will work without modification.

## Mark II Additions (New Public Methods)

- **`OllamaClient.chat_stream(messages) -> Iterator[str]`**: Stream responses token-by-token.
- **Retry policy**: Automatically applied to both `chat()` and `chat_stream()`.

## Troubleshooting

### "Assistant is unavailable after several attempts..."

This means Ollama is not reachable after 3 retries. Check:
1. Is the Ollama server running? (`ollama serve` in another terminal)
2. Is it on the right port? (default `http://localhost:11434`)
3. Check your firewall / network if running remotely.

### Slow responses or streaming not appearing

- Large models require significant compute—check CPU/GPU usage.
- Try a smaller model: `ollama pull phi` or `ollama pull neural-chat`.
- Streaming shows text as it's generated; very fast completions may appear instant.

### Model not found

```bash
ollama pull <model-name>
ollama list  # to see available models
```

## What's Intentionally Deferred to Later Marks

- **Vision input (Mark III)**: Image analysis via multimodal models.
- **Structured output (Mark III)**: JSON, function calling, tool use.
- **Persistent storage (Mark IV)**: Save/load conversation history, multi-session management.
- **Local RAG (Mark IV)**: Semantic search over documents, knowledge bases.
- **Web UI (Mark V)**: Web interface alongside terminal.

The modular design ensures these features can be added without rewriting the core.

## Comparing Mark I and Mark II

| Feature | Mark I | Mark II |
|---------|--------|---------|
| Chat responses | Non-streaming (wait for full response) | Streaming (token-by-token) |
| Error recovery | No retries; fails on first error | 3 retries with 1s → 2s → 4s backoff |
| Retry visibility | N/A | Logged to console for each attempt |
| Non-retryable errors | Treated same as others | Fail fast without retry |
| Public `chat()` method | ✓ | ✓ (enhanced with retries) |
| Conversation memory | ✓ | ✓ (unchanged) |
| Debug commands | None | `retry-test` to demo retry behavior |

## License

Local use. No warranty. No external calls home.
