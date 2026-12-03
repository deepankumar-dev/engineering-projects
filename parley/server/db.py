"""Local-first storage: one SQLite file, nothing leaves the device."""
import json
import os
import sqlite3
import time
from datetime import date, timedelta

DB_PATH = os.environ.get("PARLEY_DB", os.path.join(os.path.dirname(__file__), "..", "parley.sqlite3"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, started REAL, language TEXT, topic TEXT, level TEXT, native TEXT);
CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, session_id INTEGER, role TEXT, text TEXT, ts REAL, correction TEXT);
CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY, front TEXT, back TEXT, note TEXT,
  ease REAL DEFAULT 2.5, interval INTEGER DEFAULT 0, reps INTEGER DEFAULT 0, due TEXT);
CREATE TABLE IF NOT EXISTS days(day TEXT PRIMARY KEY, turns INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""


def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def today() -> str:
    return date.today().isoformat()


def create_session(language, topic, level, native) -> int:
    with conn() as c:
        return c.execute("INSERT INTO sessions(started,language,topic,level,native) VALUES(?,?,?,?,?)",
                         (time.time(), language, topic, level, native)).lastrowid


def get_session(sid):
    with conn() as c:
        r = c.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        return dict(r) if r else None


def add_turn(sid, role, text) -> int:
    with conn() as c:
        tid = c.execute("INSERT INTO turns(session_id,role,text,ts) VALUES(?,?,?,?)",
                        (sid, role, text, time.time())).lastrowid
        if role == "user":
            c.execute("INSERT INTO days(day,turns) VALUES(?,1) ON CONFLICT(day) DO UPDATE SET turns=turns+1", (today(),))
        return tid


def get_turn(tid):
    with conn() as c:
        r = c.execute("SELECT * FROM turns WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None


def history(sid, limit=12):
    with conn() as c:
        rows = c.execute("SELECT role,text FROM turns WHERE session_id=? ORDER BY id DESC LIMIT ?", (sid, limit)).fetchall()
    return [dict(r) for r in reversed(rows)]


def set_correction(tid, correction):
    with conn() as c:
        c.execute("UPDATE turns SET correction=? WHERE id=?", (json.dumps(correction), tid))


# ---- spaced repetition (SM-2 lite) ----
def sm2(ease, interval, reps, grade):
    """grade 0-5. Returns (ease, interval_days, reps)."""
    if grade < 3:
        return ease, 1, 0
    reps += 1
    interval = 1 if reps == 1 else 6 if reps == 2 else round(interval * ease)
    ease = max(1.3, ease + 0.1 - (5 - grade) * (0.08 + (5 - grade) * 0.02))
    return ease, interval, reps


def add_card(front, back, note=""):
    with conn() as c:
        if c.execute("SELECT 1 FROM cards WHERE front=? AND back=?", (front, back)).fetchone():
            return None
        return c.execute("INSERT INTO cards(front,back,note,due) VALUES(?,?,?,?)", (front, back, note, today())).lastrowid


def due_cards(limit=20):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM cards WHERE due<=? ORDER BY due LIMIT ?", (today(), limit))]


def grade_card(cid, grade):
    with conn() as c:
        r = c.execute("SELECT * FROM cards WHERE id=?", (cid,)).fetchone()
        if not r:
            return None
        ease, interval, reps = sm2(r["ease"], r["interval"], r["reps"], grade)
        due = (date.today() + timedelta(days=interval)).isoformat()
        c.execute("UPDATE cards SET ease=?,interval=?,reps=?,due=? WHERE id=?", (ease, interval, reps, due, cid))
        return {"id": cid, "interval": interval, "due": due}


# ---- goals & streaks ----
def get_goal() -> int:
    with conn() as c:
        r = c.execute("SELECT value FROM settings WHERE key='daily_goal'").fetchone()
        return int(r["value"]) if r else 5


def set_goal(n: int):
    with conn() as c:
        c.execute("INSERT INTO settings(key,value) VALUES('daily_goal',?) ON CONFLICT(key) DO UPDATE SET value=?", (str(n), str(n)))


def progress():
    goal = get_goal()
    with conn() as c:
        days = {r["day"]: r["turns"] for r in c.execute("SELECT day,turns FROM days")}
        due = c.execute("SELECT COUNT(*) n FROM cards WHERE due<=?", (today(),)).fetchone()["n"]
        cards = c.execute("SELECT COUNT(*) n FROM cards").fetchone()["n"]
    xp = sum(days.values()) * 10 + cards * 15
    cal = [{"day": (date.today() - timedelta(days=i)).isoformat(),
            "turns": days.get((date.today() - timedelta(days=i)).isoformat(), 0)} for i in range(27, -1, -1)]
    streak, d = 0, date.today()
    if days.get(d.isoformat(), 0) < goal:  # today not finished yet: streak counts back from yesterday
        d -= timedelta(days=1)
    while days.get(d.isoformat(), 0) >= goal:
        streak += 1
        d -= timedelta(days=1)
    return {"goal": goal, "today": days.get(today(), 0), "streak": streak, "due_cards": due, "total_cards": cards,
            "xp": xp, "level": 1 + xp // 200, "xp_into_level": xp % 200, "calendar": cal}


def session_stats(sid):
    with conn() as c:
        rows = [dict(r) for r in c.execute("SELECT role,text,correction,ts FROM turns WHERE session_id=? ORDER BY id", (sid,))]
    user = [r for r in rows if r["role"] == "user"]
    fixes = []
    for r in user:
        if r["correction"]:
            fb = json.loads(r["correction"])
            if fb.get("has_error"):
                fixes.append({"said": r["text"], "better": fb["corrected"], "why": fb.get("explanation", "")})
    dur = (rows[-1]["ts"] - rows[0]["ts"]) if len(rows) > 1 else 0
    return {"turns": len(user), "fixes": fixes, "seconds": round(dur),
            "xp_earned": len(user) * 10 + len(fixes) * 15,
            "transcript": "\n".join(
                f'{"Learner" if r["role"] == "user" else "Tutor"}: {r["text"]}' for r in rows)}
