# Laptop Health Toolkit / Dashboard

Single entry point for all six laptop-health tools, plus a combined 0-100
score. Each tool still lives in its own sibling project folder — this
doesn't duplicate their logic, it imports each script directly and calls its
existing functions/`main()`, so a fix made in one tool is automatically
picked up here too. One `requirements.txt` covers every tool.

## Setup
```bash
pip install -r requirements.txt
```

## Usage
```bash
python toolkit.py                              # combined dashboard (default)
python toolkit.py dashboard --skip Thermal Security
python toolkit.py dashboard --html              # also writes report.html (score + trend chart)
python toolkit.py storage "C:\Users\me\Downloads" --top 20
python toolkit.py storage --delete              # interactive approve/delete
python toolkit.py startup
python toolkit.py battery
python toolkit.py security
python toolkit.py thermal
python toolkit.py disk --device \\.\PhysicalDrive0
```

Running `dashboard` (or no args) appends to `data/score_history.json` so a
trend builds up over repeated (e.g. weekly, via Task Scheduler) runs.
