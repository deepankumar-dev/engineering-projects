# Parley — architecture

A local-first AI conversation tutor with a "video call" feel. Everything runs on the user's machine: no cloud AI, no accounts, no telemetry.
Original design, inspired only by the *category* of AI conversation-tutor apps.

## 1. System diagram

```
┌────────────────────────── Browser (localhost:8100) ──────────────────────────┐
│  Call UI ── orb avatar (canvas) ── captions + corrections ── review cards    │
│   │ hold-to-talk: MediaRecorder (webm/opus)        │ typed text (fallback)   │
│   │                                                 │                        │
│   │ TTS out:  <audio> from Piper  ─or─  speechSynthesis (OS offline voices)  │
└───┼─────────────────────────────────────────────────┼────────────────────────┘
    │ POST /api/stt (audio)                           │ POST /api/turn, /feedback
┌───▼──────────────────────── FastAPI (127.0.0.1 only) ───────────────────────────┐
│  stt ▸ faster-whisper (int8, CPU)   turn ▸ prompt builder + history (12 turns)  │
│  tts ▸ Piper subprocess (optional)  feedback ▸ JSON-schema-constrained grammar   │
│  sessions · SM-2 scheduler · streak/goal logic                                   │
└───────┬──────────────────────────────────────────────────────┬───────────────────┘
        │ HTTP :11434                                          │ sqlite3
   ┌────▼─────┐                                        ┌───────▼────────┐
   │  Ollama  │  qwen2.5:1.5b (call + feedback)        │ parley.sqlite3 │  sessions, turns,
   └──────────┘  qwen2.5:3b / phi3 optional            └────────────────┘  cards, days, settings
```

**Key design decision — two LLM calls per turn, decoupled.** `/api/turn` returns only the tutor's reply (fast path, the user hears it immediately).
`/api/feedback` runs *afterwards* with a JSON-schema-constrained prompt and its result appears as a caption while the tutor is speaking.
Corrections never delay the conversation.

## 2. Stack and why

| Layer | Choice | Why |
|---|---|---|
| UI | Plain HTML/CSS/JS, no build step | One-command start, tiny, works on any browser; MediaRecorder + Canvas + speechSynthesis are all built in. Move to React/Next only if you need routing/state at scale. |
| Mobile | Same UI as a PWA on the LAN, or wrap with Capacitor later | Avoids a second codebase; RN would need its own native STT/TTS bridges. |
| API | FastAPI (Python) | Whisper, Piper and Ollama clients are all Python-native; async uploads; typed request validation. |
| LLM | Ollama, `qwen2.5:1.5b` default | Best speed/quality on 4 CPU cores (see budget). Multilingual. `keep_alive: 30m` avoids reload cost. |
| STT | faster-whisper `base`, int8 | CTranslate2 is ~4x faster than reference Whisper on CPU; `vad_filter` trims silence. whisper.cpp is a fine alternative. |
| TTS | Piper if configured, else the OS's offline voices | Piper: natural, fast, offline. Browser `speechSynthesis` needs zero install. |
| Storage | SQLite | Single local file, transactional, trivially exportable. |
| Scheduling | SM-2 (lite) | Simple, proven; mistakes become flash-cards automatically. |

## 3. Latency budget

Measured on this project's dev machine (4 CPU cores, no GPU, `qwen2.5:1.5b`), one short reply (≤120 tokens):

| Stage | CPU-only (measured / typical) | With GPU | Notes |
|---|---|---|---|
| Record + upload | 0.1–0.3 s | same | localhost |
| STT (Whisper base, ~5 s clip) | ~1–3 s (typical, not yet measured here — not installed) | 0.2–0.5 s | `tiny` halves it, hurts accuracy on accents |
| **LLM reply (1.5B)** | **3–4.5 s measured** (up to ~10 s on some turns) | 0.5–1.5 s | dominant cost |
| LLM reply (3B) | ~8–10 s | 1–2 s | better grammar, too slow for natural talk on CPU |
| TTS (Piper) | 0.3–1 s | same | browser voices start instantly |
| Grammar feedback (async) | **~9–10 s measured** | 1–2 s | off the critical path |
| **Turn-around (speak → hear reply)** | **≈ 5–9 s** | **≈ 1.5–3 s** | cloud apps: ~1–2 s |

Bottleneck: **LLM token generation on CPU**. Mitigations, in order of payoff: keep the model resident (`keep_alive`), cap `num_predict`,
keep prompts short (12-turn window), use one model for both calls (a second model forced constant load/unload: turns went 3 s → 10 s),
stream the reply and speak sentence-by-sentence (not built yet — biggest remaining win), add a GPU.

## 4. Phased build plan

- **(a) Text-chat MVP — done.** Session setup, reply loop, async grammar feedback, SQLite, streak/goal, spaced-repetition review, 8 automated tests.
- **(b) STT — done and verified.** faster-whisper `base` transcribed a spoken test clip exactly: 1.3 s warm, ~39 s the first time (one-off model download). The mic and hands-free buttons enable themselves when `/api/health` reports `stt: true`. Live-microphone capture in the browser was not exercised (no mic in the test environment); hands-free voice detection is an untested energy-threshold heuristic.
- **(c) TTS — done with fallback.** Browser voices work now; set `PARLEY_PIPER_BIN` + `PARLEY_PIPER_VOICE` for Piper.
- **(d) Call polish — done.** Full-screen call, original animated tutor character ("Sol"), self-view camera tile (local only), streaming replies spoken sentence by sentence (first words at ~2.3 s vs ~4.1 s for the whole reply), interrupt-by-talking, hands-free mode, post-call summary, XP/levels and a 4-week streak calendar.
  Next: pronunciation scoring (compare the Whisper transcript with the expected sentence), scenario-based lessons, PWA install.

## 5. Honest tradeoffs vs. cloud tutors

- **Latency:** 5–9 s per turn on CPU feels like a slow walkie-talkie, not a call. Cloud apps answer in ~1–2 s. Hold-to-talk hides some of it; streaming + GPU closes most of it.
- **Model quality:** 1.5B models make grammar mistakes and sometimes hallucinate corrections. Measured here: the 3B model "corrected" a correct sentence (only a comma differed). A guard now ignores punctuation/case-only corrections, but **feedback is advisory** — the UI says "Better:", never "Wrong".
  Explanations are requested in the learner's native language but small models often ignore that.
- **Pronunciation:** Whisper transcripts tell you *what it heard*, not *how well you spoke*; real scoring needs phoneme-level models. Not attempted.
- **Avatar:** an orb, not a lip-synced face. Real lip-sync (Wav2Lip/SadTalker-class) needs a GPU and seconds per clip; deliberately excluded.
- **Privacy is the win:** no data leaves the device, works offline, no subscription.
- **Browser caveat:** Chrome's built-in `SpeechRecognition` sends audio to Google — Parley intentionally does *not* use it.
- **Windows voices:** `speechSynthesis` only speaks languages for which the OS has an installed voice pack.

## 6. Making it sound human

- **Persona prompt:** "Sol" reacts first ("Oh nice!"), uses contractions and everyday words, shares a small opinion, asks at most one easy question, and *recasts* mistakes (uses the correct form naturally) instead of lecturing.
- **Short turns:** replies are capped at two sentences (~8-22 words) both in the prompt and in code, so it feels like talking, not reading aloud. Stopping generation early also cuts latency.
- **Cleaning:** markdown, emoji, stage directions and leaked `[notes to self]` are stripped before anything is spoken.
- **Backchannels:** a short spoken "Mm-hm" / "Ah, vale" plays instantly while the model thinks (skipped ~30% of turns, never repeated twice in a row). This hides latency the way people do.
- **Voice:** Piper neural voices, slightly slower pacing with mild variation; ~0.5 s to synthesise a 4 s sentence on 4 CPU cores. Small breaths (140-360 ms) between sentences. Browser-voice fallback picks a local voice and never a cloud one.
- **Limits, honestly:** a 1.5B model still produces the odd clumsy or slightly off sentence; Piper voices are good but not indistinguishable from a person; there is no emotion/prosody control beyond pacing. Steady-state first words ~1-1.5 s, but the first turn after the model has been idle or the server restarted can take 20 s+ while it loads.
