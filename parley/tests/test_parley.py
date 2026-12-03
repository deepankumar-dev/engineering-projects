import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("PARLEY_DB", str(tmp_path / "t.sqlite3"))
    from server import db, llm, main
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setattr(llm, "chat", lambda msgs, model=None, timeout=0: "¡Hola! ¿Qué quieres comer?")
    monkeypatch.setattr(llm, "feedback", lambda u, l, lv, n: {"has_error": True, "corrected": "Quiero una pizza", "explanation": "Missing article"})
    monkeypatch.setattr(llm, "status", lambda: {"up": True, "models": ["qwen2.5:1.5b"]})
    from fastapi.testclient import TestClient
    return db, TestClient(main.app)


def test_sm2_failed_card_resets_and_good_card_grows():
    from server.db import sm2
    assert sm2(2.5, 10, 4, 1) == (2.5, 1, 0)
    e, i, r = sm2(2.5, 0, 0, 5)
    assert (i, r) == (1, 1)
    e, i, r = sm2(e, i, r, 5)
    assert (i, r) == (6, 2)
    e2, i2, r2 = sm2(e, i, r, 4)
    assert i2 == round(6 * e) and r2 == 3
    assert sm2(1.3, 6, 2, 3)[0] >= 1.3  # ease never drops below the floor


def test_full_turn_flow_creates_card_and_progress(env):
    db, c = env
    sid = c.post("/api/session", json={"language": "Spanish"}).json()["session_id"]
    r = c.post("/api/turn", json={"session_id": sid, "text": "Quiero pizza"}).json()
    assert r["reply"].startswith("¡Hola")
    fb = c.post("/api/feedback", json={"session_id": sid, "turn_id": r["user_turn_id"]}).json()
    assert fb["has_error"] and fb["card_id"]
    assert len(c.get("/api/cards/due").json()) == 1
    assert c.get("/api/progress").json()["today"] == 1


def test_duplicate_mistake_makes_one_card(env):
    db, c = env
    assert db.add_card("a", "b") is not None
    assert db.add_card("a", "b") is None


def test_grading_moves_due_date(env):
    db, c = env
    cid = db.add_card("x", "y", "n")
    out = c.post(f"/api/cards/{cid}/grade", json={"grade": 5}).json()
    assert out["due"] == (date.today() + timedelta(days=1)).isoformat()
    assert c.get("/api/cards/due").json() == []


def test_streak_counts_consecutive_days_meeting_goal(env):
    db, c = env
    db.set_goal(2)
    with db.conn() as cx:
        for back in (1, 2, 3):
            cx.execute("INSERT INTO days(day,turns) VALUES(?,?)", ((date.today() - timedelta(days=back)).isoformat(), 2))
        cx.execute("INSERT INTO days(day,turns) VALUES(?,?)", ((date.today() - timedelta(days=5)).isoformat(), 9))  # gap breaks it
    assert db.progress()["streak"] == 3


def test_validation_and_unknowns(env):
    db, c = env
    assert c.post("/api/turn", json={"session_id": 999, "text": "hi"}).status_code == 404
    assert c.post("/api/turn", json={"session_id": 1, "text": ""}).status_code == 422
    assert c.post("/api/cards/1/grade", json={"grade": 9}).status_code == 422


def test_optional_speech_stages_report_not_implemented(env, monkeypatch):
    from server import speech
    db, c = env
    monkeypatch.setattr(speech, "stt_available", lambda: False)
    monkeypatch.setattr(speech, "tts_available", lambda *a: False)
    monkeypatch.setattr(speech, "tts_languages", lambda: [])
    assert c.post("/api/tts", json={"text": "hola"}).status_code == 501
    assert c.post("/api/stt", files={"audio": ("a.webm", b"x")}).status_code == 501
    h = c.get("/api/health").json()
    assert h["ollama"] and not h["stt"] and not h["tts"]


def test_punctuation_only_correction_is_not_an_error(env, monkeypatch):
    db, c = env
    from server import llm
    monkeypatch.setattr(llm, "feedback", lambda u, l, lv, n: {"has_error": True, "corrected": "Quiero pizza por favor.", "explanation": "comma"})
    sid = c.post("/api/session", json={}).json()["session_id"]
    r = c.post("/api/turn", json={"session_id": sid, "text": "quiero pizza, por favor"}).json()
    fb = c.post("/api/feedback", json={"session_id": sid, "turn_id": r["user_turn_id"]}).json()
    assert fb["has_error"] is False and fb["card_id"] is None


def test_stream_turn_emits_deltas_then_done_and_saves(env, monkeypatch):
    import json
    from server import llm
    db, c = env
    monkeypatch.setattr(llm, "chat_stream", lambda msgs, model=None, timeout=0: iter(["Hola. ", "¿Qué tal?"]))
    sid = c.post("/api/session", json={}).json()["session_id"]
    r = c.post("/api/turn/stream", json={"session_id": sid, "text": "hola"})
    lines = [json.loads(x) for x in r.text.strip().split("\n")]
    assert [x.get("delta") for x in lines[:2]] == ["Hola. ", "¿Qué tal?"]
    assert lines[-1]["done"] and lines[-1]["reply"] == "Hola. ¿Qué tal?"
    assert [t["role"] for t in db.history(sid)][-2:] == ["user", "assistant"]


def test_summary_lists_fixes_and_xp(env, monkeypatch):
    from server import llm
    db, c = env
    monkeypatch.setattr(llm, "summarize", lambda t, l, n: "Practise verbs.\nKeep going.")
    sid = c.post("/api/session", json={}).json()["session_id"]
    r = c.post("/api/turn", json={"session_id": sid, "text": "Yo tiene hambre"}).json()
    c.post("/api/feedback", json={"session_id": sid, "turn_id": r["user_turn_id"]})
    s = c.get(f"/api/session/{sid}/summary").json()
    assert s["turns"] == 1 and len(s["fixes"]) == 1 and s["xp_earned"] == 25 and "Practise" in s["tips"]
    assert c.get("/api/session/999/summary").status_code == 404


def test_progress_has_xp_level_and_28_day_calendar(env):
    db, c = env
    p = c.get("/api/progress").json()
    assert len(p["calendar"]) == 28 and p["level"] == 1 and p["xp"] == 0


def test_clean_reply_strips_robotic_artifacts():
    from server.llm import clean_reply
    assert clean_reply("**Sol:** ¡Qué bien! 😊 (smiles) ¿Y tú?") == "¡Qué bien! ¿Y tú?"
    assert clean_reply("## Hola\n- uno").startswith("Hola")


def test_tts_reports_languages_with_voices_and_501_otherwise(env, monkeypatch):
    from server import speech
    db, c = env
    monkeypatch.setattr(speech, "tts_languages", lambda: ["Spanish"])
    monkeypatch.setattr(speech, "tts_available", lambda lang=None: lang in ("Spanish",))
    monkeypatch.setattr(speech, "synthesize", lambda text, lang: b"RIFFfake")
    assert c.post("/api/tts", json={"text": "hola", "language": "Spanish"}).content == b"RIFFfake"
    assert c.post("/api/tts", json={"text": "vanakkam", "language": "Tamil"}).status_code == 501
    assert c.get("/api/health").json()["tts_languages"] == ["Spanish"]
