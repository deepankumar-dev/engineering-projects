# Mutual Fund Scoring / Ranking (India, AMFI data)

A personal tool for ranking Indian equity and debt mutual funds using
transparent, auditable metrics — meant to actually inform SIP/investment
decisions, not a black-box predictor. Every number behind a fund's ranking
is visible in the output, not just a final score.

This is a learning-and-ownership project. `scoring/score.py` now has a
starting composite-score formula (weights + reasoning documented in that
file's module docstring) — run `python run_ranking.py` to see it applied
to the 10 configured funds, and treat that output as something to argue
with, not a finished answer. See "What's implemented" below for what's
solid vs. what's a first pass meant to be revisited.

## Project structure

```
config/            Fund universe (equity/debt, by scheme code), risk-free rate, paths
data_ingestion/     NAV history fetch + local caching + validation + cleaning (implemented)
metrics/            Annualized return, Sharpe ratio, rolling consistency, expense ratio (implemented)
scoring/            Composite score - starting formula implemented, meant to be revisited (see its docstring)
output/             Category-isolated ranking + auditable per-fund display (implemented)
tests/              Sharpe ratio reference test, category-isolation test, cleaning classifier tests
data/cache/          Local parquet cache of fetched NAV history (gitignored)
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

Smoke-test data ingestion (fetches + caches + validates every configured fund):

```bash
python -m data_ingestion.fetch
```

Run tests:

```bash
pytest
```

Run the full ranking (fetch → clean → metrics → score → rank, printed with every underlying number visible):

```bash
python run_ranking.py
```

## What's implemented

- `data_ingestion/fetch.py` — fetch, cache, and validate NAV history per AMFI scheme code
- `data_ingestion/clean.py` — repairs isolated bad NAV points (interpolation) and excludes pre-break data for genuine structural breaks (e.g. face-value redenominations) — see "Two classes of data problems" below
- `metrics/returns.py` — annualized (CAGR) return for 1/3/5-year windows
- `metrics/risk.py` — Sharpe ratio (split into a testable core formula + a NAV-based convenience wrapper) and rolling 1-year return standard deviation (a consistency measure)
- `metrics/expense_ratio.py` — lookup against a manual override table (see "Assumptions flagged for review" — this data isn't available from AMFI)
- `scoring/score.py` — a starting composite-score formula with category-specific weights (equity vs. debt) and the reasoning behind every weight written into the module docstring. **Read that docstring before changing anything** — it's meant to be argued with, not treated as correct because it's code.
- `output/rank.py` — ranks funds within a category, refuses to mix categories, prints every metric alongside the composite score with an explicit "not investment advice" disclaimer
- `run_ranking.py` — ties the whole pipeline together end to end
- `tests/test_metrics.py` — Sharpe ratio checked against an independently-derived reference calculation; annualized return checked against a known CAGR
- `tests/test_output.py` — verifies funds are never ranked across categories
- `tests/test_ingestion.py`, `tests/test_cleaning.py` — validator and cleaner checks, built directly from two real cases hit against live data (see below)

## Two classes of data problems (found against real data, not hypothetical)

Running this against live AMFI/mfapi data turned up two funds with genuinely bad-looking numbers, and they turned out to be two different kinds of problems requiring different fixes:

- **Isolated point error** — Axis Banking & PSU Debt Fund had a literal `NAV=0.0` on 2013-04-07 (a data-entry error in the source, not a real event). Fix: interpolate just that one value from its neighbors. Dropping the whole fund, or the whole surrounding window, would have thrown away over a decade of otherwise-good data for one bad row.
- **Structural break** — HDFC Liquid Fund's NAV jumped ~100x on 2015-08-30 and stayed there (a real face-value redenomination, not an error — both the before and after values are individually "correct"). Fix: exclude data from before the break when computing any metric, rather than altering the NAV values (there's nothing wrong with them) or discarding the fund.

`data_ingestion/clean.py` tells these apart by whether the series reverts back near its pre-anomaly level shortly afterward (isolated error) or settles at a durably different level (structural break) — see that module's docstring for the exact classification logic and its tolerance.

## Assumptions flagged for your review

- **Data source: `mfapi.in`, not AMFI directly.** AMFI's own historical NAV endpoint is a browser-oriented ASPX form, not a stable API; `mfapi.in` is a free, no-key, community-run JSON API that mirrors AMFI's published NAV history per scheme code. This is a third-party dependency risk worth knowing about — see the full explanation in `data_ingestion/fetch.py`'s module docstring.
- **Risk-free rate = 6.5%** (`config/settings.py: RISK_FREE_RATE`) — a rough, manually-set proxy for a short/medium-term INR rate at the time this was scaffolded. It does not update automatically and will drift out of date; reconsider it periodically, and note the Sharpe ratio is only as meaningful as this number.
- **Expense ratio has no data source at all.** AMFI/mfapi don't publish it. `metrics/expense_ratio.py` reads from `config.settings.EXPENSE_RATIO_OVERRIDES`, which is empty by default — every fund will show `expense_ratio: None` until you manually populate that dict from each fund's factsheet. See that module's docstring for sourcing options.
- **Fund universe is a hand-picked 10-fund starting set** (5 equity, 5 debt — see `config/settings.py`), not the full AMFI universe. Scheme codes were verified live against `mfapi.in` at scaffold time. Add/remove funds by editing `EQUITY_FUNDS`/`DEBT_FUNDS`.
- **Gold ETFs are a deliberate extension point, not implemented.** `config/settings.py` documents exactly how to add a `GOLD_FUNDS` category later — data ingestion and metrics need no changes; only `FUND_CATEGORIES` needs the new entry.
- **Merger/rename detection is heuristic, not authoritative.** `data_ingestion/fetch.py` flags single-day NAV moves over 15% as possible discontinuities and raises a clear error if a scheme code returns no data at all, but there's no AMFI corporate-action feed being checked — a fund could be renamed/merged without either heuristic catching it.
- **The isolated-error vs. structural-break classifier uses a fixed 30% reversion tolerance** (`data_ingestion/clean.py: REVERSION_TOLERANCE`) and looks at the average of the 5 rows before/after a flagged move. It was built and validated against exactly two real cases (see above) — it's a reasonable general rule, not something that's been stress-tested against every possible discontinuity shape (e.g. a break that itself takes a few days to "settle" might confuse the reversion check).
- **Sharpe ratio is numerically unstable for very low-volatility funds, and is excluded (not clipped) for them.** Confirmed against live data: HDFC Liquid Fund (annualized return volatility ~0.18%) showed a Sharpe ratio of roughly **-7.4**. An earlier version of `scoring/score.py` winsorized (clipped) extreme Sharpe values to `[-2, 3]`; that was replaced with a volatility gate (`SHARPE_MIN_VOLATILITY = 0.50%` in `scoring/score.py`) after realizing clipping only protects against an extreme *negative* Sharpe being unfairly punished — it does nothing about an extreme *positive* Sharpe from the same instability being unfairly rewarded. A fund whose own `annualized_volatility` (see `metrics/risk.py`) falls below the gate has its Sharpe component excluded entirely from its score (reusing the same "missing metric → renormalize" mechanism already used for expense ratio), and `output/rank.py` prints a `*` with a footnote explaining why whenever this happens, so the raw number and the scoring treatment are both visible. 0.50% was chosen because the real fund data showed a clean ~4x gap there (HDFC Liquid at 0.18% vs. the next-lowest debt fund, HDFC Ultra Short, at 0.75%) — re-examine this threshold against the data if a future fund's volatility lands close to it.

## How to interpret this

**When to actually run it**: before a SIP allocation decision, before adding a new fund to the lineup, or at an annual portfolio review — not on a schedule, and not more often than that. The underlying inputs (multi-year CAGR, Sharpe, expense ratios) don't move week to week, so running it more frequently would just re-confirm the same answer. `python run_ranking.py`, invoked by hand when a real decision is in front of you, is the right amount of automation for something you do a handful of times a year — there's no broker integration and no scheduled job here on purpose (see the git history / conversation this was built in for the reasoning: this tool is read-only and touches no money; a broker API is a different trust category and a different project).

**How much to trust a given rank**: not by the score alone — by whether the numbers behind it survive a sanity check. Concretely, before trusting a ranking:

- **Check the footnotes.** Any fund printed with a `*` had a component *excluded* from its score (see `output/rank.py`) — usually Sharpe, gated because the fund's own volatility is too low for the ratio to be numerically meaningful (see `scoring/score.py`'s volatility gate). A fund without a footnote had every component of the formula contribute normally.
- **Check for validation/cleaning output above the table.** If a fund's data needed cleaning (an interpolated bad point, or a structural break like a face-value redenomination), its numbers are a best-effort reconstruction, not raw fact — see `data_ingestion/clean.py`'s two-class handling. This has already been necessary for 2 of the 10 configured funds; it's not a hypothetical.
- **Notice when a fund wins on cost/consistency rather than raw return.** HDFC Liquid topping the debt ranking despite an excluded Sharpe and modest raw returns is real: it won on being cheapest (0.20% expense) and steadiest (1.17% consistency std) in the set, weighted that way on purpose because debt funds are scored for *steadiness*, not growth (see `scoring/score.py` point 3). If that doesn't match what you actually want from a debt allocation this year, that's a signal to revisit the category weights, not a bug in the fund's score.
- **Remember the ranking is relative to only 10 funds.** Every score is min-max normalized within this specific fund set (`scoring/score.py` point 5) — "best in category" means best among these 5 equity or 5 debt funds, not best in the Indian mutual fund universe. A fund can look strong here purely because nothing better happens to be configured.

**What would make me distrust a ranking, specifically**: a fund near the top with an unusually high expense ratio and no offsetting Sharpe/consistency advantage (worth double-checking the weights, not just accepting it); a category where every fund shows a validation warning (a sign the underlying data source, not the fund, has a problem this run); or a `composite_score` that swung a lot between two runs a few weeks apart with no real market news to explain it (a sign a metric is more volatile/unstable than the formula assumes — the Sharpe volatility gate exists precisely because this already happened once).

**What this ranking doesn't do**: pick winners going forward. Every metric here (return, Sharpe, expense ratio) is backward-looking, same limitation any historical-performance tool has. It doesn't know about a fund manager change, a mandate shift, or a market regime change that makes the last 5 years a bad guide to the next 5 — that judgment stays with you, which is the entire reason this was scaffolded to be transparent (every number auditable) rather than a black-box recommendation.
