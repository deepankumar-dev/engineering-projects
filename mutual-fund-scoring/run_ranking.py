"""
End-to-end: fetch NAV history -> compute metrics -> score -> rank, printed
per category with every underlying metric visible (see output/rank.py).

Run with:
    python run_ranking.py

Read scoring/score.py's module docstring before trusting the ranking below
it's a starting formula, explicitly meant to be argued with once you see
real output, not a finished answer.
"""

from __future__ import annotations

import logging

from category_news.panel import format_panel, get_category_panel
from config.settings import FUND_CATEGORIES, RETURN_PERIODS_YEARS, RISK_FREE_RATE
from data_ingestion.clean import clean_nav_history
from data_ingestion.fetch import fetch_and_validate
from metrics.expense_ratio import get_expense_ratio
from metrics.returns import compute_annualized_returns
from metrics.risk import annualized_volatility, rolling_1yr_return_std, sharpe_ratio
from output.rank import print_ranking, rank_all_categories
from scoring.score import compute_composite_scores

logging.basicConfig(level=logging.WARNING)


def build_fund_metrics(category: str) -> list:
    category_config = FUND_CATEGORIES[category]
    funds_metrics = []

    for fund in category_config.funds:
        raw_nav_df, report = fetch_and_validate(fund.scheme_code, fund.display_name)
        if not report.passed:
            print(f"[info] {fund.display_name}: validation flagged issues - see below")
            print(report.summary())

        nav_df, cleaning_report = clean_nav_history(raw_nav_df, fund.scheme_code)
        if cleaning_report.interpolated_dates or cleaning_report.structural_break_date is not None:
            print(cleaning_report.summary())

        returns = compute_annualized_returns(nav_df, RETURN_PERIODS_YEARS)

        funds_metrics.append(
            {
                "scheme_code": fund.scheme_code,
                "display_name": fund.display_name,
                "category": category,
                "annualized_return_1y": returns.get(1),
                "annualized_return_3y": returns.get(3),
                "annualized_return_5y": returns.get(5),
                "sharpe_ratio": sharpe_ratio(nav_df, RISK_FREE_RATE),
                "annualized_volatility": annualized_volatility(nav_df),
                "rolling_1yr_return_std": rolling_1yr_return_std(nav_df),
                "expense_ratio": get_expense_ratio(fund.scheme_code),
            }
        )

    return funds_metrics


def main():
    funds_by_category = {}
    for category in FUND_CATEGORIES:
        print(f"Fetching and computing metrics for '{category}' funds...")
        funds_metrics = build_fund_metrics(category)
        funds_by_category[category] = compute_composite_scores(funds_metrics, category)

    # Ranking is fully computed and printed FIRST, news panel SECOND - the
    # display ordering itself reinforces docs/category-news-panel-design.md's
    # boundary: the panel is context shown after the score, never an input to it
    # (see tests/test_scoring_boundary.py for the enforced version of that rule).
    ranked = rank_all_categories(funds_by_category)
    print()
    for category, ranked_df in ranked.items():
        print_ranking(category, ranked_df)
        print(format_panel(get_category_panel(category)))
        print()


if __name__ == "__main__":
    main()
