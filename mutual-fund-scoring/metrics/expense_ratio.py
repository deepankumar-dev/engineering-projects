"""
Expense ratio lookup.

FLAGGED TODO - this is a genuine data-source gap, not something left out
for your learning: AMFI's published NAV data (and mfapi.in, which mirrors
it - see data_ingestion/fetch.py) does not include expense ratios at all.
No free, no-key, machine-readable public API for Indian MF expense ratios
was found while scaffolding this project.

Options to actually fill this in, in rough order of effort:
  1. Manually populate `EXPENSE_RATIO_OVERRIDES` in config/settings.py from
     each fund's factsheet (every AMC publishes a monthly factsheet PDF
     with this number) - most reliable, least automated.
  2. Value Research (valueresearchonline.com) and Morningstar India both
     display expense ratios on fund pages - check their terms of service
     before scraping; neither offers a public free API for this as far as
     this scaffold could determine.
  3. Some AMCs publish structured (CSV/XML) scheme-level data including
     TER (Total Expense Ratio) as part of SEBI-mandated disclosures - a
     per-AMC scraper could be built, but that's real, ongoing-maintenance
     work and out of scope for this scaffold.

`EXPENSE_RATIO_OVERRIDES` in config/settings.py is now populated for the
10 funds configured in EQUITY_FUNDS/DEBT_FUNDS (option 1 above - via
Zerodha Coin, ISIN-verified against each scheme code, as of 2026-09-20 -
see that dict's comment for the full sourcing note). Adding a new fund to
the universe still requires manually adding its expense ratio here first -
this function returns None (with a warning) for any scheme not in the
table, and scoring/score.py handles that by dropping the expense
component from the score entirely if EVERY fund in a category is missing
it, or scoring a specific fund as worst-in-category if only that fund is
missing it - see scoring/score.py's docstring, point 4.
"""

from __future__ import annotations

import logging

from config.settings import EXPENSE_RATIO_OVERRIDES

logger = logging.getLogger(__name__)


def get_expense_ratio(scheme_code: int) -> float | None:
    """
    Look up a fund's expense ratio from the manual override table
    (config.settings.EXPENSE_RATIO_OVERRIDES). Returns None - with a
    warning logged - if the scheme isn't in that table, which it won't be
    for any fund until you populate it yourself (see module docstring).
    """
    if scheme_code in EXPENSE_RATIO_OVERRIDES:
        return EXPENSE_RATIO_OVERRIDES[scheme_code]

    logger.warning(
        "No expense ratio available for scheme %s - AMFI/mfapi doesn't provide this data; "
        "add it to EXPENSE_RATIO_OVERRIDES in config/settings.py (see metrics/expense_ratio.py "
        "module docstring for sourcing options).",
        scheme_code,
    )
    return None
