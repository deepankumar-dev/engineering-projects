"""
Central configuration: fund universe (by category), paths, and the
assumptions (risk-free rate, expense ratio data) that feed the metrics
module. Equity and debt are kept as separate, independently-configured
categories throughout this project — see the FUND_CATEGORIES registry
below — because they're evaluated on different terms and should never be
ranked against each other (see output/rank.py).
"""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Fund:
    scheme_code: int  # AMFI scheme code (also used as the mfapi.in lookup key)
    display_name: str
    # Used only for peer-corroboration in data_ingestion/clean.py: funds
    # sharing the same asset_class are checked against each other when
    # deciding whether a large NAV move is a real market event (e.g. two
    # silver ETFs both dropping ~30% the same week) vs. a fund-specific
    # data problem. None (the default) means "no peer group" - correct for
    # equity/debt funds, since two different companies' stock funds aren't
    # "the same asset" the way two silver ETFs are.
    asset_class: str | None = None


@dataclass(frozen=True)
class FundCategoryConfig:
    category: str  # canonical key: "equity", "debt", (future) "gold"
    funds: list  # list[Fund]
    data_source: str = "mfapi"


# --- Fund universe -----------------------------------------------------------
# Scheme codes below were looked up and verified live against mfapi.in
# (see data_ingestion/fetch.py for why mfapi.in rather than scraping AMFI's
# own historical-NAV endpoint directly) — each has a confirmed, current NAV
# history as of the time this was scaffolded. Direct-plan, growth-option
# schemes were chosen specifically (vs. regular-plan or IDCW variants)
# since those are the cleanest apples-to-apples comparison for a personal
# SIP decision: same underlying portfolio, no distributor commission drag,
# no dividend payouts complicating the return series.

EQUITY_FUNDS = FundCategoryConfig(
    category="equity",
    funds=[
        Fund(122639, "Parag Parikh Flexi Cap Fund - Direct Plan - Growth"),
        Fund(118955, "HDFC Flexi Cap Fund - Direct Plan - Growth Option"),
        Fund(118825, "Mirae Asset Large Cap Fund - Direct Plan - Growth"),
        Fund(120586, "ICICI Prudential Large Cap Fund - Direct Plan - Growth"),
        Fund(125354, "Axis Small Cap Fund - Direct Plan - Growth Option"),
    ],
)

DEBT_FUNDS = FundCategoryConfig(
    category="debt",
    funds=[
        Fund(118987, "HDFC Corporate Bond Fund - Direct Plan - Growth Option"),
        Fund(120438, "Axis Banking and PSU Debt Fund - Direct Plan - Growth Option"),
        Fund(118942, "HDFC Ultra Short to Short Term Fund - Direct Plan - Growth Option"),
        Fund(118672, "Nippon India Gilt Fund - Direct Plan - Growth Option"),
        Fund(119091, "HDFC Liquid Fund - Direct Plan - Growth Option"),
    ],
)

# The extension point below (a full "gold" FUND_CATEGORIES entry, scored
# like equity/debt) was deliberately NOT used for the holdings that follow.
# With only 3 gold/silver ETFs and no intent to choose among them (they're
# actual holdings, not candidates being compared), a composite score
# would manufacture false rigor - Sharpe ratio in particular measures
# something different for a commodity-tracking ETF (just how volatile
# gold/silver happened to be that year) than for an actively-managed fund
# (risk-adjusted manager skill). See run_holdings_snapshot.py: a plain,
# unscored table (return/volatility/expense) instead.
FUND_CATEGORIES = {
    "equity": EQUITY_FUNDS,
    "debt": DEBT_FUNDS,
}

# ISIN-verified against mfapi.in (see run_holdings_snapshot.py output /
# conversation history). METALIETF (ICICI Prudential Nifty Metal ETF) was
# deliberately excluded - despite the name, it's a metal-SECTOR equity ETF
# (steel/mining/aluminum companies), not a precious-metals holding.
GOLD_SILVER_HOLDINGS = FundCategoryConfig(
    category="gold_silver",
    funds=[
        Fund(152284, "Tata Gold Exchange Traded Fund", asset_class="gold"),
        Fund(153524, "Groww Silver ETF", asset_class="silver"),
        Fund(152285, "Tata Silver Exchange Traded Fund", asset_class="silver"),
    ],
)

# Known, OFFICIALLY VERIFIED corporate-action splits - NOT inferred from
# the data. A split is a known event with a known ratio; the industry
# standard is to divide pre-split NAV by that ratio and preserve the full
# history (see data_ingestion/clean.py: apply_known_splits), rather than
# discarding everything before it. Contrast with data_ingestion/clean.py's
# generic discontinuity classifier, which only ever sees a raw NAV jump
# and has to guess at what caused it - this table exists specifically so a
# KNOWN split never has to go through that guesswork.
#
# scheme_code -> list of {split_date, ratio, source}. "ratio" means
# pre-split NAV / ratio = split-adjusted NAV (e.g. a 10:1 split -> ratio=10).
KNOWN_SPLITS: dict = {
    153524: [  # Groww Silver ETF
        {
            "split_date": "2026-02-06",
            "ratio": 10.0,
            "source": (
                "Confirmed 10:1 split (face value Rs 10 -> Rs 1), effective 2026-02-06 - verified via "
                "web search against a corporate-actions listing, cross-checked against the raw NAV series "
                "(244.57 on 2026-02-05 -> 23.52 on 2026-02-06, a 10.4x drop; the extra ~4% beyond the "
                "official 10x ratio is real market movement from that week's silver price crash, not part "
                "of the split, and is preserved rather than discarded by dividing pre-split NAV by exactly "
                "10.0 rather than by the raw observed ratio)."
            ),
        }
    ],
}


# --- Metrics assumptions ------------------------------------------------------
# ASSUMPTION - flagged for review, not derived from live data. A reasonable
# proxy for a risk-free INR rate at scaffold time (2026), roughly in the
# range of recent RBI repo rate / short-term G-Sec yields. This does NOT
# update automatically and will drift out of date - reconsider periodically.
# The Sharpe ratio computed in metrics/risk.py is only as meaningful as this
# number; swap it for a live G-Sec yield fetch later if you want it current.
RISK_FREE_RATE = 0.065

RETURN_PERIODS_YEARS = [1, 3, 5]
ROLLING_STD_WINDOW_YEARS = 1
TRADING_DAYS_PER_YEAR = 252

# ASSUMPTION - flagged for review. AMFI's published NAV data (and mfapi.in,
# which mirrors it) does NOT include expense ratios - see metrics/expense_ratio.py.
# Populated below for the 10 funds in EQUITY_FUNDS/DEBT_FUNDS by looking up
# each fund's current Total Expense Ratio (TER) via Zerodha Coin
# (coin.zerodha.com), cross-checked against the exact ISIN from mfapi's
# scheme metadata for each scheme code (to avoid mixing up similarly-named
# funds - e.g. HDFC has both an "Ultra Short Term Fund" and an "Ultra Short
# to Short Term Fund", different funds with different ISINs). Verified as
# of 2026-09-20 - NOT auto-refreshed. Expense ratios get revised by AMCs
# periodically (typically small changes, a few basis points, but not
# guaranteed) - re-verify before trusting these for anything beyond this
# scaffold's current 10-fund set, and definitely re-verify before adding
# any new fund (do not guess/extrapolate a new fund's expense ratio from
# these).
EXPENSE_RATIO_OVERRIDES: dict = {
    # --- Equity ---
    122639: 0.0053,  # Parag Parikh Flexi Cap Fund - Direct Plan - Growth
    118955: 0.0057,  # HDFC Flexi Cap Fund - Direct Plan - Growth Option
    118825: 0.0050,  # Mirae Asset Large Cap Fund - Direct Plan - Growth
    120586: 0.0071,  # ICICI Prudential Large Cap Fund - Direct Plan - Growth
    125354: 0.0052,  # Axis Small Cap Fund - Direct Plan - Growth Option
    # --- Debt ---
    118987: 0.0032,  # HDFC Corporate Bond Fund - Direct Plan - Growth Option
    120438: 0.0030,  # Axis Banking and PSU Debt Fund - Direct Plan - Growth Option
    118942: 0.0039,  # HDFC Ultra Short to Short Term Fund - Direct Plan - Growth Option
    118672: 0.0043,  # Nippon India Gilt Fund - Direct Plan - Growth Option
    119091: 0.0020,  # HDFC Liquid Fund - Direct Plan - Growth Option
    # --- Gold/silver (verified 2026-09-22, cross-checked across 2+ sources -
    # ETF expense ratios move more than typical MF TERs; these are newer,
    # smaller-AUM funds where the realized ratio isn't fully settled yet) ---
    152284: 0.0035,  # Tata Gold Exchange Traded Fund
    153524: 0.0053,  # Groww Silver ETF
    152285: 0.0039,  # Tata Silver Exchange Traded Fund
}


# --- Paths --------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
NEWS_CACHE_DIR = CACHE_DIR / "category_news"

for _dir in (CACHE_DIR, NEWS_CACHE_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

CACHE_MAX_AGE_DAYS = 1
