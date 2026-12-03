# Category news panel: locked design

**Date**: 2026-09-22
**Status**: Locked before any code is written.
**Same discipline as** `stock-direction-classifier/docs/event-study-design.md`
— decided in writing before implementation, not discovered while coding.

## Scope and the boundary this exists to enforce

A read-only, informational news panel attached to each fund category
(`equity`, `debt`, `gold_silver`) in `run_ranking.py` / `run_holdings_snapshot.py`'s
output. It explains context ("here's what's moving this category right
now"). **It is not a feature input.** This project's entire design
philosophy so far — `output/rank.py`'s explicit disclaimer, the fully
transparent per-component score, `scoring/score.py`'s "never a black box"
framing — is the opposite of a predictive news feature, and adding one
would be a real reversal, not an extension. This doc exists specifically
to keep that from happening by accident.

**The boundary is a testable invariant, not a description**: `category_news/`
has no import path into `scoring/score.py`, and a test asserts
`composite_score` is byte-identical whether the news fetch succeeds,
fails, or the module is absent entirely. See "Enforcement" below.

## Category -> topic -> feed mapping (data, not prose)

Built from the REAL categories in `config.settings.FUND_CATEGORIES` /
`GOLD_SILVER_HOLDINGS` - not the generic "equity/banking, equity/IT"
sketch from the original proposal, which doesn't match this project's
actual fund universe. All 5 configured equity funds (Flexi Cap, Large Cap,
Small Cap) are diversified, not sector funds - so `equity` maps to broad
market news, not a sector feed. This is a correction made while writing
this doc, recorded here rather than silently adjusted.

| Category key (config) | Topic | Feed URL | Verified 2026-09-22 |
|---|---|---|---|
| `debt` | RBI monetary policy, repo rate, money market operations | `https://www.rbi.org.in/pressreleases_rss.xml` | 10 items, current (VRRR auction notice dated today) |
| `equity` | Broad market moves (Nifty/Sensex, FII/DII flows, general market news) | `https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms` | 50 items, current |
| `gold_silver` | Precious metals / bullion market | `https://economictimes.indiatimes.com/rssfeeds/50991753.cms` (ET commodities) | 50 items, current - includes live gold-price items |

**Secondary feeds identified but NOT wired into the initial mapping**
(kept as documented options, since the current fund universe doesn't need
them - adding a sector-specific fund later is exactly when these would
get used):

| Topic | Feed URL | Verified |
|---|---|---|
| Banking/finance sector | `https://economictimes.indiatimes.com/industry/banking/finance/rssfeeds/13358319.cms` | 52 items, current |
| Tech/IT sector | `https://economictimes.indiatimes.com/rssfeeds/13357270.cms` | 50 items, current |
| General top stories (fallback) | `https://economictimes.indiatimes.com/rssfeedstopstories.cms` | 53 items, current |

This is a hand-maintained lookup table (`category_news/mapper.py`), not
inference - adding a category means adding one row, not teaching a model
to guess.

## Sources - why these and not others

Unlike the NSE event study, this panel does NOT need historical depth -
it's "what's relevant right now," refreshed each run, not backtested. That
removes the RSS-archive problem that ruled out RSS for the stock project
entirely: recency is exactly what's wanted here.

- **RBI press releases**: official, first-party source (`rbi.org.in`) -
  the most authoritative possible source for the `debt` category, since
  RBI IS the entity making the rate decisions that move debt/gilt funds.
- **Economic Times sector/market feeds**: a credible, attributed,
  mainstream financial publication - explicitly NOT a low-quality
  aggregator or unattributed source. A panel labeled "informational"
  needs sourcing a reader would trust, or the label is doing false work.
- **Moneycontrol** (from the original proposal) was not used in the final
  mapping - the ET feeds already verified above cover every category
  needed, and adding a second publisher per category multiplies the
  feeds to maintain without a clear gap they'd fill. Worth adding later
  if a specific category proves to need a second source.

## Architecture

```
category_news/
  __init__.py
  sources.py     # fetch_feed(url) -> list[NewsItem] - one function, one HTTP call, no category logic
  mapper.py      # CATEGORY_TOPICS: dict[str, str] and CATEGORY_FEED_URL: dict[str, str] - the table above, as data
  models.py      # NewsItem(title, source, published_at, url, topic) - frozen dataclass
  panel.py       # get_category_panel(category_key) -> CategoryNewsPanel - the only public entry point,
                 # handles the live-fetch-with-stale-cache-fallback logic (see "Failure mode" below)
  cache/         # data/cache/category_news/<category_key>.json - last successful snapshot + fetched_at
```

`panel.py` is the ONLY module `run_ranking.py` / `run_holdings_snapshot.py`
import from. Nothing in `scoring/` imports anything from `category_news/`,
and nothing in `category_news/` imports anything from `scoring/` - see
"Enforcement."

## Failure mode - decided now, not left to whatever gets implemented

RSS feeds go down or change format without warning; this WILL happen at
some point. Three options considered: show nothing, show a stale cached
copy with an "as of" timestamp, or show an error message. **Decision:
stale-with-timestamp**, matching this project's existing honesty-over-
silence pattern (e.g. `data_ingestion/clean.py`'s "ambiguous" bucket flags
rather than hides a problem):

- **Live fetch succeeds**: show the fresh items, cache them (overwriting
  the previous snapshot) with `fetched_at = now`.
- **Live fetch fails, a cache exists**: show the cached items, clearly
  labeled `"(showing news as of <fetched_at> - live fetch failed)"` - the
  reader sees real, if stale, information and knows exactly how stale.
- **Live fetch fails, no cache exists yet** (first-ever run, or a brand
  new category): show an explicit `"No news available - <reason>"`
  message. Never an empty-looking panel with no explanation, and never a
  raw exception/traceback surfaced to the ranking output.

## Enforcement (not just convention)

Two mechanisms, mirroring the datetime-enforcement pattern from the stock
project's `news_ingestion/parser.py`:

1. **Static check**: a test parses `scoring/score.py`'s source (or uses
   `ast`/`importlib` inspection) and asserts no `category_news` import
   appears anywhere in it. This catches the boundary being violated at
   the source level, not just at runtime.
2. **Behavioral check**: a test computes `compute_composite_scores` for a
   fixed set of fund metrics three times - once with the news fetch
   mocked to succeed, once mocked to raise an exception, once with
   `category_news` uninstalled/unimportable (simulated via `sys.modules`
   patching) - and asserts `composite_score` is byte-identical (not just
   "close") across all three. If news fetch failure or success can change
   a score by even a rounding difference, the boundary isn't real.

## What this explicitly does not do

- No sentiment score computed from headlines.
- No numeric feature derived from this module ever reaches `scoring/score.py`.
- No claim about whether a headline is "good" or "bad" for a fund - just
  title, source, published date, link. The reader judges relevance, same
  "facts, not advice" posture as the rest of the tool.
- **Not a predictor.** If a later, separate study wants to test whether
  this category news actually predicts category returns, that needs its
  own locked-before-look design (same discipline as
  `stock-direction-classifier/docs/event-study-design.md`), not a quiet
  upgrade of this display-only panel.
