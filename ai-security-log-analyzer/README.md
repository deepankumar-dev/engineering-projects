# AI Security Log Analyzer

A prototype SSH intrusion-detection pipeline: synthetic auth logs → parser → rule
engine + Isolation Forest anomaly detector → LLM-generated incident summaries →
Streamlit triage dashboard.

**This is a one-day scoped prototype using synthetic data.** It is not a
production security tool — see [Limitations](#limitations).

## Architecture

```
data/auth.log ──▶ parser.py ──▶ SQLite (events) ──▶ rules.py ────────┐
                                                   └▶ ml_detector.py ─┤
                                                                      ▼
                                                          SQLite (alerts)
                                                                      │
                                                       llm_explainer.py
                                                     (Claude API, cached,
                                                      template fallback)
                                                                      │
                                                                      ▼
                                                        Streamlit dashboard
```

- **Parser** (`src/parser.py`): regex-parses sshd `auth.log` lines into typed
  events, hashing each raw line so re-ingesting the same file never
  duplicates rows.
- **Rules** (`src/rules.py`, thresholds in `src/rules_config.py`): three
  deterministic rules — brute force (many failures, one user, one IP),
  credential stuffing (many distinct users, one IP, low attempts each), and
  odd-hour login (successful login 00:00–05:00).
- **ML detector** (`src/ml_detector.py`): an Isolation Forest over 5-minute,
  per-IP behavioral features (attempts, failure ratio, distinct users, mean
  gap between attempts, night fraction) — catches patterns the fixed rules
  miss.
- **LLM explainer** (`src/llm_explainer.py`): asks an LLM for a two-sentence,
  evidence-cited explanation and one recommended action per alert. Detection
  itself is always deterministic — the LLM only writes prose, never severity.
  Tries Groq first (`GROQ_API_KEY`, free tier), falls back to Anthropic
  (`ANTHROPIC_API_KEY`) if set, and falls back to a per-rule template if
  neither key is configured or the call fails — so the pipeline never breaks
  offline. Results are cached on disk in `llm_cache/`.
- **Dashboard** (`src/dashboard.py`): password-gated Streamlit app with an
  alerts-over-time chart, filterable alert table, and per-alert detail view
  showing the summary, recommended action, and raw evidence log lines.

## Results

Evaluated on synthetic, generator-labeled SSH logs, tuned on the first half
of the timeline and scored on the held-out second half
(`python -m src.evaluate`, output also written to
`data/evaluation_results.json`):

| Rule | Precision | Recall |
|---|---|---|
| brute_force | 1.00 | 1.00 |
| credential_stuffing | 1.00 | 1.00 |
| odd_hour_login | 1.00 | 1.00 |

These are measured with `python -m src.evaluate` (seed `42` in
`generate_logs.py`), scored only on the held-out second half of the
timeline. Perfect scores here reflect a small, clean synthetic dataset
sized for a one-day demo, not real-world SSH traffic — see
[Limitations](#limitations). Re-run `evaluate.py` yourself before quoting
these numbers anywhere; if you change `rules_config.py` or the generator,
regenerate this table.

## Quickstart

```bash
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash; use .venv\Scripts\activate on cmd/PowerShell
pip install -r requirements.txt

cp .env.example .env            # optional: add a free GROQ_API_KEY for real LLM summaries

python -m src.pipeline          # generates data, ingests, detects, summarizes
python -m src.evaluate          # prints precision/recall per rule
pytest -v                       # run the test suite

streamlit run src/dashboard.py  # open the dashboard (default password: changeme)
```

Everything works with **no API key**: `llm_explainer.py` falls back to a
template summary per rule type when neither `GROQ_API_KEY` nor
`ANTHROPIC_API_KEY` is set, or the API call fails.

### Getting a free Groq API key

1. Sign up (no credit card) at [console.groq.com](https://console.groq.com).
2. Create a key at [console.groq.com/keys](https://console.groq.com/keys).
3. Put it in `.env` as `GROQ_API_KEY=...`, then re-run
   `python -m src.summarize` (or delete `llm_cache/` and re-run
   `python -m src.pipeline`) to regenerate summaries using the live model.

## Docker

```bash
docker build -t log-analyzer .
docker run -p 8501:8501 -e DASHBOARD_PASSWORD=changeme log-analyzer
```

## Deploying to Streamlit Community Cloud

1. Push this repo to GitHub.
2. On [share.streamlit.io](https://share.streamlit.io), create a new app
   pointing at `src/dashboard.py`.
3. Run `python -m src.pipeline` locally first and commit `data/auth.log`,
   `data/labels.json`, and `data/logs.db` (or add a startup step that runs
   the pipeline on first boot) so the deployed app has demo data preloaded.
4. Set `DASHBOARD_PASSWORD` (and optionally `ANTHROPIC_API_KEY`) as app
   secrets in the Streamlit Cloud dashboard.

## Design decisions

- **Idempotent ingestion**: each raw log line is hashed (`line_hash`, unique
  constraint) so reloading `auth.log` never creates duplicate events.
- **Deterministic detection, LLM for prose only**: rules and the Isolation
  Forest decide what fires and how severe it is; Claude only explains an
  alert after the fact. This keeps detection reproducible and testable.
- **Held-out evaluation**: thresholds in `rules_config.py` were chosen
  looking only at the first half of the synthetic timeline; `evaluate.py`
  reports precision/recall on the second half only.

## Limitations

- **Data is synthetic**, generated by `src/generate_logs.py` with a fixed
  random seed. Precision/recall numbers reflect how well the rules fit this
  generator's attack patterns, not real-world SSH traffic.
- Single log source (SSH auth logs only) — no nginx/web logs, no
  authentication into other services.
- SQLite + a single Streamlit process; not designed for concurrent writers
  or large-scale ingestion.
- The password gate is a basic shared-secret check, not real auth (no JWT,
  no per-user accounts, no session expiry).
- The Isolation Forest is trained fresh on each pipeline run over all
  available data (including any attacks) rather than on a curated
  known-clean baseline — in production you'd train only on vetted normal
  traffic.

## Extending this into the month-plan version

This codebase is the intended starting point for the fuller version: add
nginx log parsing, two more rules, move SQLite → PostgreSQL with real
migrations, replace the Streamlit UI with a React frontend, add JWT auth,
and evaluate against a real (or more realistic simulated) attack lab instead
of a single fixed-seed generator.
