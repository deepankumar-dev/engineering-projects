"""Parley API. Bound to localhost only; serves the web UI too."""
import json
import os
import re
import unicodedata

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db, llm, speech

app = FastAPI(title="Parley", docs_url="/api/docs", openapi_url="/api/openapi.json")
WEB = os.path.join(os.path.dirname(__file__), "..", "web")

WHISPER_LANG = {"English": "en", "Spanish": "es", "French": "fr", "German": "de", "Japanese": "ja", "Hindi": "hi", "Tamil": "ta", "Italian": "it"}


class NewSession(BaseModel):
    language: str = "Spanish"
    topic: str = "Ordering food at a restaurant"
    level: str = "beginner"
    native: str = "English"


class Turn(BaseModel):
    session_id: int
    text: str = Field(min_length=1, max_length=1000)


class Ref(BaseModel):
    session_id: int
    turn_id: int


class Grade(BaseModel):
    grade: int = Field(ge=0, le=5)


class Goal(BaseModel):
    daily_goal: int = Field(ge=1, le=100)


def _norm(s: str) -> str:
    """Case/punctuation/whitespace-insensitive form, so 'corrections' that only touch commas or capitals are ignored."""
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", s)).strip()


def _messages(sid):
    s = db.get_session(sid)
    if not s:
        raise HTTPException(404, "unknown session")
    msgs = [{"role": "system", "content": llm.tutor_system(s["language"], s["level"], s["topic"], s["native"])}]
    msgs += [{"role": h["role"], "content": h["text"]} for h in db.history(sid)]
    return s, msgs


@app.get("/api/health")
def health():
    st = llm.status()
    return {"ollama": st["up"], "models": st["models"], "model": llm.MODEL, "stt": speech.stt_available(),
            "tts": speech.tts_available(), "tts_languages": speech.tts_languages(), "languages": list(WHISPER_LANG)}


@app.post("/api/session")
def new_session(body: NewSession):
    sid = db.create_session(body.language, body.topic, body.level, body.native)
    _, msgs = _messages(sid)
    msgs.append({"role": "user", "content": "(The call just connected. Say a short, natural hello and ask me one easy question about the topic.)"})
    try:
        opener = llm.chat(msgs)
    except llm.LLMError as e:
        raise HTTPException(503, str(e))
    tid = db.add_turn(sid, "assistant", opener)
    return {"session_id": sid, "turn_id": tid, "reply": opener}


@app.post("/api/turn")
def turn(body: Turn):
    s, _ = _messages(body.session_id)
    user_tid = db.add_turn(body.session_id, "user", body.text.strip())
    _, msgs = _messages(body.session_id)
    try:
        reply = llm.chat(msgs)
    except llm.LLMError as e:
        raise HTTPException(503, str(e))
    tid = db.add_turn(body.session_id, "assistant", reply)
    return {"user_turn_id": user_tid, "turn_id": tid, "reply": reply, "progress": db.progress()}


@app.post("/api/turn/stream")
def turn_stream(body: Turn):
    """NDJSON: {"delta": "..."} lines, then {"done": true, ...}. The UI speaks each sentence as soon as it completes."""
    _messages(body.session_id)
    user_tid = db.add_turn(body.session_id, "user", body.text.strip())
    _, msgs = _messages(body.session_id)

    def gen():
        parts = []
        try:
            for piece in llm.chat_stream(msgs):
                parts.append(piece)
                yield json.dumps({"delta": piece}) + "\n"
        except llm.LLMError as e:
            yield json.dumps({"error": str(e)}) + "\n"
            return
        reply = llm.clean_reply("".join(parts))
        tid = db.add_turn(body.session_id, "assistant", reply)
        yield json.dumps({"done": True, "reply": reply, "turn_id": tid, "user_turn_id": user_tid, "progress": db.progress()}) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.get("/api/session/{sid}/summary")
def summary(sid: int, tips: bool = True):
    s = db.get_session(sid)
    if not s:
        raise HTTPException(404, "unknown session")
    st = db.session_stats(sid)
    out = {k: st[k] for k in ("turns", "fixes", "seconds", "xp_earned")}
    out["tips"] = ""
    if tips and st["turns"]:
        try:
            out["tips"] = llm.summarize(st["transcript"], s["language"], s["native"])
        except llm.LLMError:
            pass
    return out


@app.post("/api/feedback")
def feedback(body: Ref):
    s = db.get_session(body.session_id)
    t = db.get_turn(body.turn_id)
    if not s or not t or t["session_id"] != body.session_id or t["role"] != "user":
        raise HTTPException(404, "unknown turn")
    try:
        fb = llm.feedback(t["text"], s["language"], s["level"], s["native"])
    except llm.LLMError as e:
        raise HTTPException(503, str(e))
    if fb is None:
        return {"has_error": False, "corrected": t["text"], "explanation": "", "card_id": None}
    if fb["has_error"] and _norm(fb["corrected"]) == _norm(t["text"]):
        fb = {"has_error": False, "corrected": t["text"], "explanation": ""}  # small models flag punctuation-only "errors"
    db.set_correction(body.turn_id, fb)
    card = db.add_card(t["text"], fb["corrected"], fb["explanation"]) if fb["has_error"] and fb["corrected"].strip() != t["text"].strip() else None
    return {**fb, "card_id": card}


@app.post("/api/stt")
async def stt(audio: UploadFile = File(...), language: str = Form("English")):
    if not speech.stt_available():
        raise HTTPException(501, "Local speech-to-text not installed: pip install faster-whisper")
    data = await audio.read()
    if len(data) > 15_000_000:
        raise HTTPException(413, "audio too large")
    return {"text": speech.transcribe(data, WHISPER_LANG.get(language))}


class TTSReq(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: str = "English"


@app.post("/api/tts")
def tts(body: TTSReq):
    if not speech.tts_available(body.language):
        raise HTTPException(501, f"No Piper voice for {body.language}; the browser's built-in offline voices are used instead")
    return Response(speech.synthesize(body.text, body.language), media_type="audio/wav")


@app.get("/api/progress")
def progress():
    return db.progress()


@app.put("/api/goal")
def goal(body: Goal):
    db.set_goal(body.daily_goal)
    return db.progress()


@app.get("/api/cards/due")
def due():
    return db.due_cards()


@app.post("/api/cards/{cid}/grade")
def grade(cid: int, body: Grade):
    r = db.grade_card(cid, body.grade)
    if not r:
        raise HTTPException(404, "unknown card")
    return r


@app.get("/")
def index():
    return FileResponse(os.path.join(WEB, "index.html"))


app.mount("/", StaticFiles(directory=WEB), name="web")
