"""
Gold/silver holdings snapshot: fetch -> clean -> metrics -> plain table.

Deliberately NOT a ranking. Unlike run_ranking.py, this does not compute a
composite_score. With only 3 gold/silver ETFs, and no intent to choose
among them (these are actual holdings, not candidates being compared), a
composite score would manufacture false rigor - see config/settings.py's
GOLD_SILVER_HOLDINGS comment for the full reasoning. This just shows the
real numbers for each holding, side by side, and stops there.

Run with:
    python run_holdings_snapshot.py
"""

from __future__ import annotations

import logging

import pandas as pd

from category_news.panel import format_panel, get_category_panel
from config.settings import GOLD_SILVER_HOLDINGS, RETURN_PERIODS_YEARS
from data_ingestion.clean import apply_known_splits, clean_nav_history
from data_ingestion.fetch import fetch_and_validate
from metrics.expense_ratio import get_expense_ratio
from metrics.returns import compute_annualized_returns
from metrics.risk import annualized_volatility

logging.basicConfig(level=logging.WARNING)

DISCLAIMER = (
    "Informational snapshot of actual holdings, not investment advice, and not a ranking - "
    "these 3 ETFs aren't being compared to decide which to buy, only reported side by side."
)


def build_holdings_snapshot() -> pd.DataFrame:
    """
    Two-phase pattern, required for peer-corroboration to work correctly
    (see data_ingestion/clean.py): first fetch every holding and build a
    SEPARATE, split-adjusted copy of each for peer use only, THEN run each
    fund's own (still-raw) series through clean_nav_history, which applies
    its own known-split adjustment internally as step 0.

    IMPORTANT: `raw_by_fund` (unadjusted) is what gets passed as each
    fund's own `df` into clean_nav_history - never the pre-adjusted copy.
    clean_nav_history already adjusts its own `df` internally; passing an
    already-adjusted primary series in would apply the split TWICE (this
    was a real bug caught by comparing Groww Silver ETF's output against
    its expected 10:1-adjusted values - a spurious "double discontinuity"
    gave it away). `adjusted_by_fund` exists ONLY to build peer_dfs.
    """
    raw_by_fund = {}
    adjusted_by_fund = {}
    for fund in GOLD_SILVER_HOLDINGS.funds:
        raw_nav_df, report = fetch_and_validate(fund.scheme_code, fund.display_name)
        if not report.passed:
            print(f"[info] {fund.display_name}: validation flagged issues - see below")
            print(report.summary())
        raw_by_fund[fund.scheme_code] = raw_nav_df
        adjusted, _ = apply_known_splits(raw_nav_df, fund.scheme_code)
        adjusted_by_fund[fund.scheme_code] = adjusted

    rows = []
    for fund in GOLD_SILVER_HOLDINGS.funds:
        peer_dfs = [
            adjusted_by_fund[peer.scheme_code]
            for peer in GOLD_SILVER_HOLDINGS.funds
            if peer.scheme_code != fund.scheme_code and peer.asset_class == fund.asset_class
        ]

        nav_df, cleaning_report = clean_nav_history(raw_by_fund[fund.scheme_code], fund.scheme_code, peer_dfs=peer_dfs)
        if any(
            (
                cleaning_report.interpolated_dates,
                cleaning_report.corroborated_dates,
                cleaning_report.ambiguous_dates,
                cleaning_report.structural_break_date is not None,
            )
        ):
            print(cleaning_report.summary())

        returns = compute_annualized_returns(nav_df, RETURN_PERIODS_YEARS)

        rows.append(
            {
                "display_name": fund.display_name,
                "annualized_return_1y": returns.get(1),
                "annualized_return_3y": returns.get(3),
                "annualized_return_5y": returns.get(5),
                "annualized_volatility": annualized_volatility(nav_df),
                "expense_ratio": get_expense_ratio(fund.scheme_code),
            }
        )

    return pd.DataFrame(rows)


def print_holdings_snapshot(df: pd.DataFrame) -> None:
    print("=" * 100)
    print(f"GOLD/SILVER HOLDINGS - {DISCLAIMER}")
    print("=" * 100)

    if df.empty:
        print("  (no holdings configured)")
        return

    formatted = df.copy()
    for col in ("annualized_return_1y", "annualized_return_3y", "annualized_return_5y", "expense_ratio"):
        formatted[col] = formatted[col].apply(lambda v: f"{v:.2%}" if pd.notna(v) else "N/A")
    formatted["annualized_volatility"] = formatted["annualized_volatility"].apply(
        lambda v: f"{v:.2%}" if pd.notna(v) else "N/A"
    )

    print(formatted.to_string(index=False))
    print()
    print(format_panel(get_category_panel(GOLD_SILVER_HOLDINGS.category)))
    print()


def main():
    print(f"Fetching and computing metrics for {len(GOLD_SILVER_HOLDINGS.funds)} gold/silver holdings...")
    df = build_holdings_snapshot()
    print()
    print_holdings_snapshot(df)


if __name__ == "__main__":
    main()
