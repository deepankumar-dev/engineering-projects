# Insider Threat Detection

An unsupervised anomaly-detection system for **User & Entity Behavior Analytics
(UBA/UEBA)**-style logs. It flags employee-days whose activity is
statistically anomalous *relative to that employee's own historical
baseline* — the pattern real insider-threat and data-exfiltration incidents
actually show (e.g. a disgruntled employee logging in at 2am from a new
location and mass-copying sensitive files shortly before resigning).

This is a **decision-support tool for security/HR analyst triage**, not an
automated accusation or punishment system. See [Privacy & Ethics](#privacy--ethics)
below.

## What it does

1. **`generate_data.py`** — generates a realistic synthetic UBA dataset:
   ~40 simulated employees (across engineer / finance / sales / hr / it_admin
   / support roles) over 9 weeks of workdays. Each employee has a **stable
   personal baseline** (typical login hour, files accessed, sensitive files
   accessed, data transferred, off-hours rate, foreign-IP rate, failed-login
   rate) that day-to-day activity is sampled around — because in reality,
   "normal" behavior varies enormously from person to person (an IT admin
   touching dozens of sensitive files a day is routine; a support rep doing
   the same is alarming).

   It then **plants a small number of clearly anomalous bursts**: for 4
   employees, in the 1-2 workdays immediately before a simulated
   resignation date, it overwrites their activity with the classic
   pre-resignation exfiltration signature — a ~1-3am login, a first-time
   foreign IP, sensitive-file access at 6-12x their personal baseline, a
   data transfer at 5-9x baseline plus a fixed exfil payload, and several
   failed login attempts. 8 employee-day records (out of 1,701 total) are
   planted anomalies.

2. **`detect.py`** — the detection pipeline:
   - **Per-employee feature engineering**: for each employee, computes a
     *robust* personal baseline (median + MAD — median absolute deviation)
     for login hour, files accessed, sensitive files accessed, and data
     transferred. Median/MAD is used instead of mean/std because it is far
     less sensitive to being dragged around by the very outliers we're
     trying to detect. Each day's activity is then converted into a
     **z-score relative to that employee's own history**, plus binary red
     flags such as "first time this employee has logged in from a foreign
     IP" and "off-hours login, which is rare for this employee specifically."
   - **Model**: a single **global Isolation Forest** trained on these
     employee-relative features. This combines the strengths of both
     approaches — one well-regularized model (a true per-employee model
     would wildly overfit on ~40 data points per person) that still judges
     everyone against *their own* normal, because the input features are
     already person-relative by construction.
   - **Scoring & ranking**: every employee-day gets an anomaly score
     (higher = more anomalous); results are sorted descending.
   - **Explanations**: each flagged record includes a plain-language
     breakdown of *why* it was flagged, e.g.:
     `+1110% vs personal baseline for data transfer (z=23.3); off-hours
     login at 1.7h (rare for this employee); first-time foreign IP login;
     5 failed login attempts`.

## Why unsupervised, per-employee-baseline anomaly detection (and not a
## generic global classifier)

- **No reliable labels exist.** Real insider-threat incidents are rare,
  under-reported, and often only confirmed (if ever) long after the fact
  through a legal/HR investigation. There is no large, trustworthy,
  labeled "malicious vs. benign" dataset to train a supervised classifier
  on — and even if there were, it would be specific to whatever attacks
  happened to occur historically, generalizing poorly to novel behavior.
  Unsupervised anomaly detection sidesteps this: it asks "does this look
  unusual?" rather than "does this match a known attack pattern?", so it
  can catch novel exfiltration methods it has never seen labeled examples
  of.
- **"Normal" is person-specific, not population-wide.** A finance analyst
  who accesses 10 sensitive files a day is unremarkable; a sales rep doing
  the same on a single day is a red flag. A global classifier or a global
  threshold ("flag anyone who transfers >500MB") either misses genuinely
  anomalous behavior from high-baseline employees or drowns analysts in
  false positives from naturally high-activity roles. Scoring each
  employee against *their own* historical baseline (via per-employee
  z-scores) is what makes the signal meaningful, and is standard practice
  in production UEBA tooling.
- **Isolation Forest is a strong, well-justified fit** for this exact
  setting: it explicitly isolates points that are "few and different"
  using random partitioning, needs no labels, handles multivariate
  interactions well (e.g. moderately high transfer + off-hours + foreign
  IP compounding, even if no single feature crosses a hard threshold),
  scales to large feature sets, and doesn't assume any particular
  distribution shape for "normal."

## Privacy & Ethics

This tool is intended strictly as **decision support for a trained security
or HR analyst**, not an automated enforcement mechanism. In any real
deployment:

- **Human-in-the-loop review is mandatory.** A high anomaly score is a
  prompt to investigate, never grounds for disciplinary action on its own.
  Statistical outliers include legitimate explanations (a big one-off
  project deliverable, a genuine business trip, a new manager's expanded
  access) far more often than malicious ones.
- **Legal and HR oversight is required** before any monitoring like this is
  deployed on real employee data, including compliance with applicable
  labor law, works-council/union agreements, and data-protection
  regulation (e.g. GDPR, CCPA) — this typically requires documented
  purpose limitation, retention limits, and employee notice.
- **Minimize false accusations.** Ranked/explained output (rather than a
  binary "flagged/not flagged") is intentional: it gives analysts the
  actual evidence to reason about a case rather than a black-box verdict,
  and helps prevent over-reliance on the model's score alone.
- **This is a portfolio/demo project using entirely synthetic data.** No
  real employee data, logs, or PII is used anywhere in this repository.

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Demo commands

```bash
python generate_data.py
python detect.py
```

### `generate_data.py` output

```
Wrote 1701 employee-day records for 40 employees to data/uba_logs.csv
Planted anomalous employee-day records: 8
Planted anomaly employee_ids and resignation dates:
  E023: resignation ~2026-07-27
  E015: resignation ~2026-07-28
  E009: resignation ~2026-07-28
  E014: resignation ~2026-07-27
```

### `detect.py` output (actual run)

```
====================================================================================================
Insider Threat Detection - Ranked Anomaly Report (top 15 of 1701 employee-days)
====================================================================================================

#1  E009 (finance)  2026-07-27  score=0.822 *** PLANTED ANOMALY ***
     +1110% vs personal baseline for data transfer (z=23.3); +625% vs personal baseline for sensitive-file access (z=16.9); +330% vs personal baseline for total file access (z=17.8); off-hours login at 1.7h (rare for this employee); first-time foreign IP login; 5 failed login attempts

#2  E009 (finance)  2026-07-24  score=0.819 *** PLANTED ANOMALY ***
     +955% vs personal baseline for data transfer (z=20.1); +688% vs personal baseline for sensitive-file access (z=18.5); +355% vs personal baseline for total file access (z=19.2); off-hours login at 2.9h (rare for this employee); first-time foreign IP login; 5 failed login attempts

#3  E023 (finance)  2026-07-27  score=0.819 *** PLANTED ANOMALY ***
     +1149% vs personal baseline for data transfer (z=25.7); +1111% vs personal baseline for sensitive-file access (z=67.4); +399% vs personal baseline for total file access (z=15.2); off-hours login at 2.0h (rare for this employee); first-time foreign IP login; 3 failed login attempts

#4  E015 (it_admin)  2026-07-27  score=0.818 *** PLANTED ANOMALY ***
     +557% vs personal baseline for data transfer (z=14.3); +982% vs personal baseline for sensitive-file access (z=36.4); +460% vs personal baseline for total file access (z=13.6); off-hours login at 1.1h (rare for this employee); first-time foreign IP login; 4 failed login attempts

#5  E023 (finance)  2026-07-24  score=0.818 *** PLANTED ANOMALY ***
     +984% vs personal baseline for data transfer (z=22.0); +833% vs personal baseline for sensitive-file access (z=50.6); +457% vs personal baseline for total file access (z=17.4); off-hours login at 1.8h (rare for this employee); first-time foreign IP login; 3 failed login attempts

#6  E015 (it_admin)  2026-07-28  score=0.817 *** PLANTED ANOMALY ***
     +676% vs personal baseline for data transfer (z=17.4); +564% vs personal baseline for sensitive-file access (z=20.9); +349% vs personal baseline for total file access (z=10.3); off-hours login at 1.6h (rare for this employee); first-time foreign IP login; 5 failed login attempts

#7  E014 (it_admin)  2026-07-24  score=0.815 *** PLANTED ANOMALY ***
     +763% vs personal baseline for data transfer (z=21.4); +1008% vs personal baseline for sensitive-file access (z=27.2); +440% vs personal baseline for total file access (z=15.4); off-hours login at 1.8h (rare for this employee); first-time foreign IP login; 2 failed login attempts

#8  E014 (it_admin)  2026-07-27  score=0.810 *** PLANTED ANOMALY ***
     +940% vs personal baseline for data transfer (z=26.4); +667% vs personal baseline for sensitive-file access (z=18.0); +312% vs personal baseline for total file access (z=10.9); off-hours login at 2.2h (rare for this employee); first-time foreign IP login; 2 failed login attempts

#9  E040 (hr)  2026-07-20  score=0.670
     off-hours login at 22.3h (rare for this employee)

#10  E003 (hr)  2026-06-26  score=0.670
     off-hours login at 23.6h (rare for this employee)

...

====================================================================================================
Summary: 8 planted anomalous employee-days in the full dataset (1701 total records).
         8/8 planted anomalies appear in the top 15 ranked results.
         Ranks of all planted anomalies: [1, 2, 3, 4, 5, 6, 7, 8]
         7 non-planted records also appear in top 15 (worth analyst review, but not necessarily false positives -- see README).

Full ranked results written to output/ranked_anomalies.csv
```

**All 8 planted exfiltration-burst records rank #1-#8** out of 1,701
employee-days, with a clear score gap (~0.81-0.82 for planted anomalies vs.
~0.66-0.67 for the next tier), and every normal day for every other
employee stays well below them, unflagged.

## Files

```
insider-threat-detection/
├── generate_data.py       # synthetic UBA dataset generator
├── detect.py               # per-employee feature engineering + Isolation Forest + ranked report
├── data/uba_logs.csv       # generated dataset (1,701 employee-day records)
├── output/ranked_anomalies.csv   # full ranked results with explanations
├── requirements.txt
└── README.md
```

## Feature schema (`data/uba_logs.csv`)

| column | description |
|---|---|
| `employee_id` | simulated employee identifier |
| `role` | job role (affects baseline activity level) |
| `date` | activity date |
| `login_hour` | hour of day (0-24) of login |
| `days_since_last_login` | gap since employee's previous login |
| `files_accessed_count` | total files accessed that day |
| `sensitive_files_accessed_count` | subset of files flagged sensitive |
| `data_transferred_mb` | data transferred/downloaded that day (MB) |
| `off_hours_access` | login outside typical working hours |
| `foreign_ip_login` | login from an unfamiliar/foreign IP |
| `failed_login_attempts` | failed authentication attempts that day |
| `is_planted_anomaly` | ground-truth flag (synthetic data only, for evaluation) |
