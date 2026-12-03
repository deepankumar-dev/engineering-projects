# Lessons learned: verify before trusting, in both directions

**Date**: 2026-09-22
**Why this exists**: four separate incidents across this project and its
companion (`stock-direction-classifier`) all turned out to be the same
underlying failure class, caught only because of a consistent habit of
checking outputs rather than trusting them. Writing it down once, as a
deliberate practice, is worth more than four scattered commit messages -
this is the kind of thing worth being able to point to later (a portfolio
write-up, an interview) as "how I actually work," not just "bugs I fixed."

## The four incidents

1. **NAV=0.0 data error** (`mutual-fund-scoring`, Axis Banking & PSU Debt
   Fund) - a literal zero NAV on one date, a genuine data-entry error in
   the AMFI/mfapi source, silently corrupting Sharpe ratio and consistency
   calculations into `NaN`/nonsense until the validator was extended to
   check for non-positive NAV explicitly.
2. **Silver crash misclassification** (`mutual-fund-scoring`, Tata Silver
   ETF) - a real ~30% single-day market move (a historic, independently-
   confirmed silver crash) landed right on the discontinuity classifier's
   reversion-tolerance boundary and got auto-interpolated away as if it
   were a data error, erasing genuine market history.
3. **False truncation alarm** (`stock-direction-classifier`, NSE
   announcements spike) - the opposite direction: a "silent API
   truncation" finding that looked alarming turned out to be a bug in the
   *test script itself* (comparing raw date strings alphabetically -
   `"Feb" < "Jan"` - instead of parsed dates), not a real API limitation.
4. **RSS BOM encoding bug** (`mutual-fund-scoring`, `category_news`) -
   RBI's feed ships a UTF-8 BOM before its XML declaration; parsing
   decoded text left it in place and the XML parser rejected the entire
   feed as malformed, silently producing an empty panel with no error
   surfaced until it was checked directly.

## The actual pattern

**"It returned something" and "it returned the right thing" are treated
as two separate claims, and both get checked - not just the first one.**
A function that returns a value without raising isn't evidence the value
is correct; a script that reports a problem isn't evidence the problem is
real. Every incident above is a version of skipping one of these checks:
#1, #2, and #4 are cases where something LOOKED like it worked (a number
came back, a feed parsed once, an average got computed) but the output
was wrong. #3 is the mirror case - a finding LOOKED alarming and was
accepted as true before being verified against the actual data.

**That symmetry matters as much as the catches themselves.** It would
have been easy to treat #3 differently from #1/#2/#4 - to "fix" a scary
false alarm with a workaround (the originally-proposed recursive
count-based re-querying) instead of checking whether the alarm was even
real. The discipline that caught the three real bugs is the same
discipline that stopped a fourth "fix" from being built for a problem
that didn't exist: verify before reacting, whether the symptom looks
scary or boring, whether it points at a bug or points away from one.

## What this looks like in practice, concretely

- A validator gets extended the moment a new failure mode is found (`#1`
  led directly to `n_nonpositive_nav` becoming an explicit check, not just
  a note).
- A "fix" gets checked against real data before being trusted (`#2`'s
  classifier decision was verified against an independently-confirmed
  news event, not assumed correct because the code ran without error).
- A surprising finding gets re-derived before being written down as fact
  (`#3`'s cap claim was walked back the moment a more precise check was
  requested, and the correction was kept in the written record rather
  than quietly edited away).
- A live end-to-end run is trusted less than a live end-to-end run that
  was actually READ (`#4` was caught specifically because the `debt`
  panel's live output was inspected, not just "the script exited 0").

## Where this should keep showing up

Every new data source in either project should get the same treatment
this doc describes after the fact: don't assume a fetch that didn't raise
returned correct data, and don't assume a suspicious-looking result is a
real problem until it's checked against ground truth. This isn't a
one-time cleanup - it's the standing bar for anything touching external,
unofficial, or undocumented data sources (which is most of what both
projects depend on: `mfapi.in`, NSE's unofficial APIs, RSS feeds).
