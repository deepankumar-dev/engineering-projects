"""
The two enforcement tests from docs/category-news-panel-design.md's
"Enforcement" section - these are what make "category_news never feeds
the score" an actual, checked invariant instead of just a description in
a doc nobody re-reads. If either test breaks, someone crossed the boundary
this project's whole design philosophy depends on (see output/rank.py's
disclaimer, scoring/score.py's module docstring) - fix the code, not the test.
"""

import inspect
import sys
from unittest.mock import patch

from category_news.models import CategoryNewsPanel
from scoring.score import compute_composite_scores


def _fund(scheme_code, blended_return, sharpe, consistency, volatility=0.02):
    return {
        "scheme_code": scheme_code,
        "display_name": f"Fund {scheme_code}",
        "category": "debt",
        "annualized_return_1y": blended_return,
        "annualized_return_3y": blended_return,
        "annualized_return_5y": blended_return,
        "sharpe_ratio": sharpe,
        "annualized_volatility": volatility,
        "rolling_1yr_return_std": consistency,
        "expense_ratio": None,
    }


def test_static_scoring_module_has_no_category_news_import():
    """scoring/score.py's source must never mention category_news - checked at the source level, not just behaviorally."""
    import scoring.score as score_module

    source = inspect.getsource(score_module)
    assert "category_news" not in source, (
        "scoring/score.py references category_news - this violates the boundary in "
        "docs/category-news-panel-design.md. The news panel must stay display-only."
    )


def test_composite_score_identical_whether_news_fetch_succeeds():
    funds = [_fund(1, 0.06, 0.9, 0.03), _fund(2, 0.07, 1.2, 0.02), _fund(3, 0.05, 0.6, 0.05)]

    baseline = compute_composite_scores([dict(f) for f in funds], "debt")

    with patch(
        "category_news.panel.get_category_panel",
        return_value=CategoryNewsPanel(category="debt", items=[], fetched_at=None, is_stale=False),
    ):
        with_news_ok = compute_composite_scores([dict(f) for f in funds], "debt")

    assert [f["composite_score"] for f in baseline] == [f["composite_score"] for f in with_news_ok]


def test_composite_score_identical_whether_news_fetch_fails():
    funds = [_fund(1, 0.06, 0.9, 0.03), _fund(2, 0.07, 1.2, 0.02), _fund(3, 0.05, 0.6, 0.05)]

    baseline = compute_composite_scores([dict(f) for f in funds], "debt")

    with patch("category_news.panel.get_category_panel", side_effect=RuntimeError("feed is down")):
        with_news_failing = compute_composite_scores([dict(f) for f in funds], "debt")

    assert [f["composite_score"] for f in baseline] == [f["composite_score"] for f in with_news_failing]


def test_composite_score_identical_whether_category_news_is_importable_at_all():
    funds = [_fund(1, 0.06, 0.9, 0.03), _fund(2, 0.07, 1.2, 0.02), _fund(3, 0.05, 0.6, 0.05)]

    baseline = compute_composite_scores([dict(f) for f in funds], "debt")

    # Simulate category_news being completely absent/unimportable. If
    # scoring genuinely never depends on it (which it shouldn't), removing
    # it from sys.modules and blocking re-import can't change the result.
    removed = {name: mod for name, mod in list(sys.modules.items()) if name.startswith("category_news")}
    for name in removed:
        del sys.modules[name]
    try:
        with patch.dict(sys.modules, {"category_news": None}):
            without_module = compute_composite_scores([dict(f) for f in funds], "debt")
    finally:
        sys.modules.update(removed)

    assert [f["composite_score"] for f in baseline] == [f["composite_score"] for f in without_module]
