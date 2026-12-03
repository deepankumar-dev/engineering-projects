# Credential Leak Monitor

A domain/email breach-exposure monitor — the same product category as Have I
Been Pwned's domain-monitoring feature. You register a company domain and/or
a list of email addresses to watch; the tool checks whether those identities
appear in known data-breach dumps, tells you which breach, when it happened,
and what fields were exposed (password hash, username, etc.), and flags
**new** exposures as they appear (e.g. from a freshly ingested breach feed).

## Scope decision: simulated breach data, not dark-web scraping

This project deliberately does **not** crawl Tor, the dark web, or any real
underground marketplace to source breach data. That's out of scope for a
demo project for good reasons:

- **Legal/ToS risk**: scraping underground marketplaces or paste sites can
  violate computer-fraud and platform terms-of-service laws in most
  jurisdictions, even for "research" purposes.
- **Handling real stolen credentials is itself a liability.** Storing or
  redistributing genuine leaked passwords/PII — even for a demo — creates
  real privacy and security exposure and could itself constitute a data
  breach.
- **It's unnecessary to prove the concept.** A real leak-monitoring backend
  (HIBP, Constella, SpyCloud, etc.) is fundamentally a **pipeline +
  matching problem**: ingest breach records from a feed into a database,
  index by email, and match against a watchlist. The sourcing mechanism
  (a paid threat-intel feed, a vendor API, manual analyst upload) is a
  separate, orthogonal concern from the matching/alerting logic this
  project demonstrates.

Instead, this project builds against two data sources:

1. **A local, synthetic "breach dump" database** (`data/seed_breaches.py`)
   that generates ~450 realistic-*looking* but entirely fake leaked
   records — fake emails, fake usernames, fake (deterministic, clearly
   non-cryptographic) "password hashes" — spread across four **clearly
   fictional** named breaches:
   - `ExampleForum2023Leak`
   - `FakeSaaS2022Leak`
   - `SampleShopMart2021Leak`
   - `DemoGameNetwork2020Leak`

   This is the **primary, always-working demo mode** and represents what a
   real leak-monitoring pipeline would look like *after* ingesting records
   from a legitimate breach-data feed — we're simulating the ingested data,
   not the (out-of-scope) collection mechanism.

2. **The real, public Have I Been Pwned (HIBP) API**
   (`https://haveibeenpwned.com/api/v3`), used opportunistically:
   - `GET /api/hibp-status` performs a short-timeout reachability check
     against HIBP's unauthenticated `/breaches` endpoint to confirm
     internet access — no key required for this.
   - Real per-account breach checks (`GET /breachedaccount/{email}`)
     require a **paid HIBP API key** (sent via the `hibp-api-key` header).
     If you set the `HIBP_API_KEY` environment variable, `/api/watch` and
     `/api/check` will also query the real HIBP API for each watched email
     and merge the result in (see `app/hibp.py`). Without a key, the app
     runs fully functional demos using only the local simulated database —
     this is expected and documented, not an error state.

## Architecture

```
credential-leak-monitor/
  app/
    __init__.py      Flask app factory
    db.py             SQLite schema + connection helpers
    hibp.py           Real HIBP API client (reachability check + optional keyed lookups)
    services.py       Core matching/watchlist/alerting logic
    routes.py         Flask routes (REST API + dashboard)
    templates/
      dashboard.html  Simple server-rendered dashboard
  data/
    seed_breaches.py  Generates the synthetic breach dataset (~450 records / 4 breaches)
    leak_monitor.db   SQLite DB (created at runtime, gitignored)
  tests/
    demo_flow.py      Automated end-to-end smoke test of the full demo flow
  run.py              Entrypoint (python run.py)
  requirements.txt
```

### Data model (SQLite)

- `breaches` — one row per (synthetic) breach: name, date, description.
- `breach_records` — one row per leaked record: email, username,
  password_hash, leaked_fields (JSON list).
- `watchlist` — identities (emails) a user has registered to monitor.
- `exposures` — join table recording, per (watched identity, breach,
  source), when it was **first detected**. This is what makes "new
  exposure" detection possible: re-checking only reports a match as *new*
  the first time it's recorded here.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/` | Dashboard: watchlist + exposure status, known breaches |
| GET | `/api/health` | Liveness check |
| GET | `/api/hibp-status` | Real-HIBP reachability + whether an API key is configured |
| POST | `/api/watch` | Register `{"emails": [...], "domain": "..."}`; runs an immediate check and returns results |
| GET | `/api/watch` | List watchlist with current exposure status |
| POST | `/api/check` | Re-check **all** watched identities; returns `new_exposures` (what a polling/alerting job would act on) |
| POST | `/api/check/<identity>` | Re-check one identity |
| GET | `/api/breaches` | List all breaches in the local simulated DB |
| POST | `/api/admin/add-breach` | Add a new **synthetic** breach + records (used to demo "a new leak appears") |

Domain registration (`"domain": "..."`) is recorded for reporting purposes;
since we don't have directory access to enumerate a real org's mailboxes,
the actual matching path is per-email — pass specific addresses in
`"emails"` (in a real deployment this would pair with the org's own
directory export or a corporate SSO integration).

## Setup

```bash
python -m pip install -r requirements.txt
python data/seed_breaches.py --reset   # builds the synthetic breach DB (data/leak_monitor.db)
python run.py                          # starts the server on http://127.0.0.1:5000
```

Optional — enable real HIBP account lookups (requires a paid HIBP API key):

```bash
export HIBP_API_KEY=your_key_here      # Windows PowerShell: $env:HIBP_API_KEY = "..."
```

## Demo commands (exact flow used to validate this project)

```bash
# 1. Build the synthetic breach dataset (4 fake breaches, ~450 records)
python data/seed_breaches.py --reset

# 2. Start the server (separate terminal)
python run.py

# 3. Confirm HIBP reachability (works without a key; account lookups need one)
curl http://127.0.0.1:5000/api/hibp-status

# 4. Register a domain + two emails: one is planted in the seed data as
#    exposed (priya.patel@examplecorp-demo.com), one is clean.
curl -X POST http://127.0.0.1:5000/api/watch \
  -H "Content-Type: application/json" \
  -d '{"domain":"examplecorp-demo.com","emails":["priya.patel@examplecorp-demo.com","freshclean.user@examplecorp-demo.com"]}'
# -> priya.patel@... reported exposed=true with breach_name=ExampleForum2023Leak,
#    breach_date, and leaked_fields ["email","username","password_hash"]
# -> freshclean.user@... reported exposed=false

# 5. Simulate a brand-new breach appearing (e.g. from a freshly ingested feed)
#    that contains the PREVIOUSLY CLEAN email.
curl -X POST http://127.0.0.1:5000/api/admin/add-breach \
  -H "Content-Type: application/json" \
  -d '{"name":"NewFakeService2024Leak","breach_date":"2024-05-01","description":"...", \
       "records":[{"email":"freshclean.user@examplecorp-demo.com","username":"freshclean","password_hash":"sha256$fake...","leaked_fields":["email","username","password_hash"]}]}'

# 6. Re-check: freshclean.user@... now appears in `new_exposures` (the alert signal).
curl -X POST http://127.0.0.1:5000/api/check
# -> new_exposures: [{"identity": "freshclean.user@examplecorp-demo.com", "breaches": [...NewFakeService2024Leak...]}]

# 7. Re-checking again does NOT re-report it (no duplicate alert) — only
#    genuinely new matches appear in new_exposures on each run.
curl -X POST http://127.0.0.1:5000/api/check
# -> new_exposures: []

# 8. View the dashboard
open http://127.0.0.1:5000/
```

There's also an automated version of steps 3-7 in `tests/demo_flow.py`:

```bash
python run.py &                 # or PORT=5000 python run.py
python tests/demo_flow.py       # BASE_URL env var if not on port 5000
```

This was run during development and all assertions passed: the known-exposed
identity was correctly flagged with full breach detail, the clean identity
was correctly reported clean, and after injecting a new synthetic breach the
previously-clean identity was correctly flagged in `new_exposures` on the
next check (and not re-flagged on the check after that).

## What a production version would add

- Swap the polling `/api/check` endpoint for a scheduled job (cron / Celery
  beat) plus a real notification channel (email/Slack webhook) on
  `new_exposures`.
- Ingest from a licensed breach-data feed (or the paid HIBP domain-search /
  account-search APIs) into the same `breaches` / `breach_records` schema
  instead of (or alongside) the synthetic seed data — the matching and
  alerting logic is already feed-agnostic.
- Hash/salt comparison for password reuse detection would need the *user's*
  current password hash, never a plaintext password, and should be done
  with k-anonymity (like HIBP's Pwned Passwords API) rather than storing
  raw hashes.
- Authn/authz on the API, per-tenant watchlists, and encryption at rest for
  the watchlist itself (a watchlist of a company's real employee emails is
  sensitive).
