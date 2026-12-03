"""
Tests for output/rank.py: funds must never be ranked across incompatible
categories (equity vs. debt).
"""

import pytest

from output.rank import rank_all_categories, rank_funds


def _fund(scheme_code, category, score):
    return {
        "scheme_code": scheme_code,
        "display_name": f"Fund {scheme_code}",
        "category": category,
        "annualized_return_1y": 0.1,
        "annualized_return_3y": 0.12,
        "annualized_return_5y": 0.11,
        "sharpe_ratio": 0.8,
        "rolling_1yr_return_std": 0.05,
        "expense_ratio": 0.01,
        "composite_score": score,
    }


def test_rank_funds_orders_by_composite_score_descending():
    funds = [_fund(1, "equity", 0.5), _fund(2, "equity", 0.9), _fund(3, "equity", 0.2)]

    ranked = rank_funds("equity", funds)

    assert list(ranked["scheme_code"]) == [2, 1, 3]
    assert list(ranked["rank"]) == [1, 2, 3]


def test_rank_funds_rejects_mismatched_category():
    funds = [_fund(1, "equity", 0.5), _fund(2, "debt", 0.9)]

    with pytest.raises(ValueError):
        rank_funds("equity", funds)


def test_rank_all_categories_never_mixes_categories():
    funds_by_category = {
        "equity": [_fund(1, "equity", 0.9), _fund(2, "equity", 0.1)],
        "debt": [_fund(3, "debt", 0.99), _fund(4, "debt", 0.05)],
    }

    ranked = rank_all_categories(funds_by_category)

    assert set(ranked.keys()) == {"equity", "debt"}
    assert set(ranked["equity"]["scheme_code"]) == {1, 2}
    assert set(ranked["debt"]["scheme_code"]) == {3, 4}
    # A debt fund's higher composite_score (0.99) must never cause it to
    # outrank an equity fund - categories are ranked independently, so
    # equity's own top fund (score 0.9) should still be equity's rank 1.
    assert ranked["equity"].iloc[0]["scheme_code"] == 1
    assert ranked["debt"].iloc[0]["scheme_code"] == 3


def test_rank_funds_empty_list_returns_empty_dataframe():
    ranked = rank_funds("equity", [])
    assert ranked.empty
