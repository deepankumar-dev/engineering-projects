# Fleet Health Monitor

A lightweight agent runs on each laptop, collects the same health checks as
`laptop-health-dashboard` (reused directly, not duplicated), and reports to
a central server so an admin can see at a glance which machines have low
disk space, worn batteries, security gaps, or other flagged issues — the
college-lab / small-office use case.

## Architecture
- `server/app.py` — Flask app. Stores the latest report per machine in
  SQLite (`server/fleet.db`), serves a dashboard at `/`, and a JSON API at
  `/api/machines`.
- `agent/agent.py` — imports `laptop-health-dashboard/dashboard.py`'s check
  functions directly, assembles a report, and POSTs it to the server.

## Auth model (read this before deploying beyond a trusted LAN)
Both sides share one bearer token (`FLEET_API_KEY`). That's the minimum
viable model for a trusted LAN / small office demo — it is **not**
per-device auth. For a real rollout:
- Issue a distinct API key per device so one compromised laptop can be
  revoked without rotating everyone else's key.
- Put the server behind HTTPS (a reverse proxy like Caddy/nginx is enough)
  — the token currently travels in plaintext over HTTP.

## Setup

**Server** (run once, anywhere reachable from the fleet):
```bash
cd server
pip install -r requirements.txt
set FLEET_API_KEY=your-shared-secret        # PowerShell: $env:FLEET_API_KEY="..."
python app.py
```
Dashboard: http://<server-host>:5000/

**Agent** (run on each machine, e.g. weekly via Task Scheduler):
```bash
cd agent
pip install -r requirements.txt
set FLEET_API_KEY=your-shared-secret
set FLEET_SERVER_URL=http://<server-host>:5000
python agent.py
```

## Requirement
The agent requires the `laptop-health-dashboard` sibling project to exist
two directories up — it reuses `dashboard.AREAS` rather than re-implementing
the checks, so fixes made there are picked up automatically here too.
