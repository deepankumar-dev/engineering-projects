"""Minimal FastAPI wrapper around the sandboxed judge core."""
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
from core import cleanup_stale_containers, judge_submission
from languages import DEFAULT_LANGUAGE, LANGUAGES

PROBLEMS_DIR = Path(__file__).resolve().parent.parent / "problems"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="CodeJudge API")
app.mount("/static", StaticFiles(directory=STATIC_DIR, html=True), name="static")


@app.on_event("startup")
def _startup():
    db.init_db()
    cleanup_stale_containers()


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


class SubmitRequest(BaseModel):
    problem_id: str
    code: str
    language: str = DEFAULT_LANGUAGE


def _load_problem(problem_id: str) -> dict:
    problem_file = PROBLEMS_DIR / problem_id / "problem.json"
    if not problem_file.exists():
        raise HTTPException(status_code=404, detail=f"unknown problem_id '{problem_id}'")
    return json.loads(problem_file.read_text())


@app.get("/problems")
def list_problems():
    problems = []
    for d in sorted(PROBLEMS_DIR.iterdir()):
        problem_file = d / "problem.json"
        if problem_file.exists():
            data = json.loads(problem_file.read_text())
            problems.append({
                "id": data["id"],
                "title": data["title"],
                "description": data["description"],
            })
    return problems


@app.get("/problems/{problem_id}")
def get_problem(problem_id: str):
    problem = _load_problem(problem_id)
    return {
        "id": problem["id"],
        "title": problem["title"],
        "description": problem["description"],
    }


@app.get("/languages")
def list_languages():
    return [{"id": lid, "label": lang["label"]} for lid, lang in LANGUAGES.items()]


@app.post("/submit")
def submit(req: SubmitRequest):
    if req.language not in LANGUAGES:
        raise HTTPException(status_code=400, detail=f"unknown language '{req.language}'")
    problem = _load_problem(req.problem_id)
    report = judge_submission(req.code, problem, req.language)
    submission_id = db.save_submission(req.problem_id, req.code, report, req.language)
    return {"submission_id": submission_id, **report}


@app.get("/submissions")
def get_submissions(problem_id: str | None = None):
    return db.list_submissions(problem_id=problem_id)


@app.get("/submissions/{submission_id}")
def get_submission(submission_id: str):
    submission = db.get_submission(submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="unknown submission_id")
    return submission
