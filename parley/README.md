# Parley

Local-first AI language tutor with a "video call" style practice session. Runs entirely on your machine via [Ollama](https://ollama.com).
See `ARCHITECTURE.md` for the design, latency budget and tradeoffs.

## Run
```
ollama pull qwen2.5:1.5b
pip install -r requirements.txt
run.bat            # or: python -m uvicorn server.main:app --host 127.0.0.1 --port 8100
```
Open http://127.0.0.1:8100. The three dots (top right) show Ollama / speech-to-text / text-to-speech status.

## Optional upgrades
- **Microphone:** `pip install faster-whisper` (first use downloads the Whisper model once; after that it is offline).
- **Natural voices (Piper):** `pip install piper-tts`, then download voices into `voices/`, e.g. `cd voices && python -m piper.download_voices es_ES-davefx-medium`. Voices used: English, Spanish, French, German, Italian, Hindi (see `server/speech.py`). Tamil and Japanese have no Piper voice and use your browser's offline voices.
- **Better grammar feedback:** `PARLEY_FEEDBACK_MODEL=qwen2.5:3b` (slower; a second model costs load time on CPU-only machines).
- Other env vars: `PARLEY_MODEL`, `PARLEY_WHISPER` (tiny/base/small), `PARLEY_DB`, `OLLAMA_HOST`.

## Data
Everything is in `parley.sqlite3` next to this folder (sessions, turns, review cards, daily counts). Delete the file to reset. Nothing is uploaded.

## Test
`python -m pytest -q` (Ollama is mocked; 11 tests).
