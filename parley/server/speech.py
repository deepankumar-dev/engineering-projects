"""Local speech stages. Both degrade gracefully: if not installed, the API reports it and the UI falls back.

STT: faster-whisper (pip install faster-whisper).
TTS: Piper neural voices (pip install piper-tts; voices in ./voices, see README). Languages without a Piper voice
     (e.g. Tamil, Japanese) fall back to the browser's own offline voices.
"""
import io
import os
import tempfile
import threading
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE_DIR = os.environ.get("PARLEY_VOICES", os.path.join(HERE, "..", "voices"))
WHISPER_SIZE = os.environ.get("PARLEY_WHISPER", "base")  # tiny/base/small: base is ~1-3 s for 5 s of audio on 4 CPU cores

# language -> Piper voice name (files: <name>.onnx + <name>.onnx.json in VOICE_DIR)
VOICES = {
    "English": "en_US-lessac-medium", "Spanish": "es_ES-davefx-medium", "French": "fr_FR-siwis-medium",
    "German": "de_DE-thorsten-medium", "Italian": "it_IT-paola-medium", "Hindi": "hi_IN-pratham-medium",
}

_whisper = None
_voices: dict = {}
_lock = threading.Lock()  # one synthesis at a time; keeps CPU free for the LLM


def stt_available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def _voice_path(language):
    name = VOICES.get(language)
    p = os.path.join(VOICE_DIR, f"{name}.onnx") if name else ""
    return p if p and os.path.exists(p) else ""


def tts_languages() -> list:
    try:
        import piper  # noqa: F401
    except ImportError:
        return []
    return [l for l in VOICES if _voice_path(l)]


def tts_available(language=None) -> bool:
    return bool(tts_languages()) if language is None else language in tts_languages()


def transcribe(audio_bytes: bytes, language: str | None) -> str:
    global _whisper
    from faster_whisper import WhisperModel
    if _whisper is None:
        _whisper = WhisperModel(WHISPER_SIZE, device="cpu", compute_type="int8")
    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
        f.write(audio_bytes)
        path = f.name
    try:
        segs, _ = _whisper.transcribe(path, language=language, vad_filter=True, beam_size=1)
        return " ".join(s.text.strip() for s in segs).strip()
    finally:
        os.unlink(path)


def synthesize(text: str, language: str) -> bytes:
    """WAV bytes. Slightly slower than default pacing and with a touch of variation, which reads as calmer and less robotic."""
    from piper import PiperVoice
    from piper.config import SynthesisConfig
    path = _voice_path(language)
    if not path:
        raise FileNotFoundError(f"no Piper voice for {language}")
    with _lock:
        if path not in _voices:
            _voices[path] = PiperVoice.load(path)
        cfg = SynthesisConfig(length_scale=1.06, noise_scale=0.75, noise_w_scale=0.9)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            _voices[path].synthesize_wav(text, w, syn_config=cfg)
    return buf.getvalue()
