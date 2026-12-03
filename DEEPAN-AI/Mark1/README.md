# Deepan AI Mark I — Local-First Chat Assistant

A zero-API-key terminal chat assistant powered by a locally running Ollama server. All inference runs on your machine—no cloud APIs, no external dependencies beyond `requests`.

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
Starting Deepan AI (Mark I)...
✓ Connected to Ollama (llama3)
Type 'exit' or 'quit' to leave, 'clear' to reset memory.

You:
```

## Usage

### Basic Chat

Type your message and press Enter:

```
You: Hello, what is machine learning?
Assistant: Machine learning is a subset of artificial intelligence...

You:
```

The assistant maintains full conversation memory across turns—it remembers what you've said.

### Special Commands

- **`clear`** — Reset conversation memory (starts fresh without exiting).
- **`exit` or `quit`** — End the program.
- **Ctrl+C** — Interrupt (also exits cleanly).

### Configuration

Edit `config.py` to customize:

```python
OLLAMA_BASE_URL = "http://localhost:11434"  # Ollama server address
MODEL_NAME = "llama3"                       # Model to use
SYSTEM_PROMPT = "..."                       # Assistant personality
```

To use a different model (e.g., mistral):

```bash
ollama pull mistral
```

Then change `MODEL_NAME = "mistral"` in `config.py`.

## Architecture

### File Structure

```
deepan_ai_mark1/
├── main.py              # Entry point & chat loop
├── ollama_client.py     # OllamaClient: wraps HTTP calls to Ollama API
├── conversation.py      # ConversationMemory: manages chat history
├── config.py            # Constants (URLs, model name, system prompt)
├── requirements.txt     # Python dependencies
└── README.md            # This file
```

### Key Design Principles

- **Modular**: `OllamaClient` and `ConversationMemory` are independent, testable classes with no cross-dependencies.
- **Generic signatures**: The `chat()` method takes/returns plain text, enabling future vision or multimodal support without changes to `main.py`.
- **Local-first**: Zero external APIs—all inference runs on your machine.
- **Error handling**: User-friendly error messages instead of raw tracebacks.

## Troubleshooting

### "Could not reach Ollama — is `ollama serve` running?"

Make sure you've started the Ollama server in a separate terminal:

```bash
ollama serve
```

### Slow responses

Large models like `llama3` require significant compute. If responses are slow:
- Check your CPU/GPU usage.
- Try a smaller model: `ollama pull phi` or `ollama pull neural-chat`.

### Model not found

If you see a 404 or "model not found" error:

```bash
ollama pull <model-name>
ollama list  # to see available models
```

## What's Intentionally Deferred to Later Marks

This is **Mark I—a foundation**, not a finished feature set. Planned for future Marks:

- **Vision input (Mark II)**: Image analysis via multimodal models.
- **Automated error recovery (Mark II+)**: Retry logic, graceful degradation, fallback models.
- **Streaming responses (Mark III)**: Real-time token-by-token output.
- **Structured output (Mark III)**: JSON, function calling, tool use.
- **Persistent storage (Mark IV)**: Save/load conversation history, multi-session management.
- **Local RAG (Mark IV)**: Semantic search over documents, knowledge bases.
- **Web UI (Mark V)**: Web interface alongside terminal.

The modular design ensures these features can be added as new modules without rewriting the core.

## License

Local use. No warranty. No external calls home.
