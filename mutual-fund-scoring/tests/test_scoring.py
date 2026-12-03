"""
Tests for scoring/score.py - the Sharpe volatility gate.

Built directly from a real case: HDFC Liquid Fund measured 0.18% annualized
volatility (vs. 0.75%+ for every other debt fund in the universe) and a
Sharpe ratio of ~-7.4 - numerically unstable because Sharpe's denominator
is that same near-zero volatility. An earlier version of this formula
winsorized (clipped) the Sharpe value instead; these tests specifically
also cover why that was replaced - clipping only protects against an
extreme NEGATIVE Sharpe, not the symmetric case of an extreme POSITIVE
Sharpe from the same instability being unfairly rewarded. Excluding the
component entirely (this version) fixes both directions.
"""

from scoring.score import SHARPE_MIN_VOLATILITY, compute_composite_scores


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


def test_gated_funds_sharpe_is_excluded_not_scored_as_worst_or_best():
    # A near-zero-volatility fund with a wildly negative Sharpe (the real
    # HDFC Liquid case).
    funds = [
        _fund(1, 0.06, 0.92, 0.03),
        _fund(2, 0.06, 1.06, 0.02),
        _fund(3, 0.07, 1.85, 0.02),
        _fund(4, 0.05, 0.57, 0.06),
        _fund(5, 0.07, -7.43, 0.01, volatility=0.0018),  # gated - below SHARPE_MIN_VOLATILITY
    ]

    scored = compute_composite_scores(funds, "debt")
    gated = next(f for f in scored if f["scheme_code"] == 5)

    assert "sharpe_ratio" in gated["excluded_metrics"]
    assert gated["sharpe_ratio"] == -7.43  # raw value preserved for the audit trail


def test_gated_fund_does_not_skew_other_funds_normalization():
    funds = [
        _fund(1, 0.06, 0.92, 0.03),
        _fund(2, 0.06, 1.06, 0.02),
        _fund(3, 0.07, 1.85, 0.02),
        _fund(4, 0.05, 0.57, 0.06),
        _fund(5, 0.07, -7.43, 0.01, volatility=0.0018),
    ]

    scored = compute_composite_scores(funds, "debt")
    scores_by_id = {f["scheme_code"]: f["composite_score"] for f in scored}

    # The other four funds' Sharpe ratios (0.57 to 1.85, a real spread)
    # should still discriminate meaningfully between them - not get
    # collapsed toward 1.0 because -7.43 is defining the scale's floor.
    assert scores_by_id[4] < scores_by_id[1] < scores_by_id[2]


def test_gate_is_symmetric_extreme_positive_sharpe_also_excluded():
    # The specific blind spot winsorization had: a gated fund with an
    # extreme POSITIVE Sharpe must NOT be rewarded as if it were genuinely
    # excellent. Fund 3 here is mediocre on every OTHER dimension - the
    # only way it could win is if its implausible +8.5 Sharpe were (wrongly)
    # treated as "best in category" instead of excluded.
    funds = [
        _fund(1, 0.07, 0.9, 0.01),  # best return, best consistency
        _fund(2, 0.06, 1.0, 0.02),
        _fund(3, 0.05, 8.5, 0.06, volatility=0.0015),  # worst return+consistency, gated Sharpe
    ]

    scored = compute_composite_scores(funds, "debt")
    gated = next(f for f in scored if f["scheme_code"] == 3)

    assert "sharpe_ratio" in gated["excluded_metrics"]
    # If the +8.5 Sharpe were counted (as winsorization's blind spot would
    # have allowed), fund 3 could still come out on top despite being
    # worst on both other dimensions. Excluding it means fund 3 should
    # rank last, matching its actual (non-Sharpe) performance.
    assert gated["composite_score"] == min(f["composite_score"] for f in scored)


def test_funds_above_volatility_threshold_are_never_gated():
    funds = [
        _fund(1, 0.06, 0.8, 0.03, volatility=0.02),
        _fund(2, 0.07, 1.2, 0.02, volatility=0.015),
        _fund(3, 0.05, 0.5, 0.05, volatility=0.03),
    ]
    assert all(f["annualized_volatility"] >= SHARPE_MIN_VOLATILITY for f in funds)

    scored = compute_composite_scores(funds, "debt")

    for f in scored:
        assert "sharpe_ratio" not in f["excluded_metrics"]

    scores_by_id = {f["scheme_code"]: f["composite_score"] for f in scored}
    assert scores_by_id[3] < scores_by_id[1] < scores_by_id[2]
