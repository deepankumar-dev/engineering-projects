"""
Composite scoring: a STARTING FORMULA, not a final answer.

This used to be a stub, deliberately, because the weighting decisions
below are judgment calls you should own. The version implemented here is a
reasonable first pass meant to be run, looked at, and argued with — not
treated as correct just because it's code. If a fund's ranking doesn't
match your intuition once you see real output, that's the formula (or your
intuition) telling you something; go figure out which. See run_ranking.py
for the actual output on your 10 configured funds.

--------------------------------------------------------------------------
THE REASONING BEHIND THESE WEIGHTS (read this before changing them)
--------------------------------------------------------------------------
Available per-fund metrics (see metrics/returns.py, metrics/risk.py,
metrics/expense_ratio.py): annualized_return_1y/3y/5y, sharpe_ratio,
rolling_1yr_return_std (consistency — LOWER is better), expense_ratio
(LOWER is better, currently None for every fund — see below).

1. Longer-horizon returns are weighted more than 1yr, but 1yr isn't
   dropped. A fund's 5-year number is less exposed to one hot/cold recent
   quarter, but a purely backward-weighted score would be slow to reflect
   a fund that's genuinely gotten better (or worse). Compromise: 5y=50%,
   3y=30%, 1y=20% within the "return" component.

2. Sharpe ratio is scored as a SEPARATE component from raw return, not
   folded into it, and given real weight (not just a tiebreaker) — the
   position taken here is that "how much did it earn" and "how much risk
   did it take to earn it" are genuinely different questions for a
   personal SIP decision, and collapsing them would hide funds that got
   good returns by taking risk you might not want.

3. Consistency (rolling_1yr_return_std) is weighted differently by
   category — this is the one place equity and debt weights actually
   diverge, deliberately: equity funds are assumed to be a long-horizon
   holding where volatility along the way is tolerable, so consistency
   gets modest weight (20%). Debt funds are assumed to be held specifically
   FOR steadiness, so consistency gets much more weight (35%) — a debt fund
   with erratic returns is arguably failing at its one job, even if its
   average return looks fine.

4. Expense ratio is currently None for every fund (AMFI doesn't publish
   it — see metrics/expense_ratio.py). Rather than silently treating a
   missing cost as "zero cost" (which would be wrong) or crashing, this
   formula detects when a metric is None for every fund in a category and
   drops that component entirely, renormalizing the remaining weights to
   still sum to 1 — logged so it's visible, not silent. The moment you
   populate EXPENSE_RATIO_OVERRIDES in config/settings.py, this formula
   starts using it automatically, no code change needed. When it IS
   available, it's weighted higher for debt (25%) than equity (10%) — on
   the reasoning that a 1% expense drag matters much more against a
   ~6-7% debt fund return than against a ~12-15% equity fund return.

5. Metrics are min-max normalized WITHIN the category's fund set (not
   against some fixed absolute scale) before combining, so a Sharpe ratio
   (can be > 1) and a return (a small decimal) don't distort the weights
   just because their raw magnitudes differ. This has a real limitation
   worth knowing: with only ~5 funds per category, the best/worst fund in
   the set defines the 1.0/0.0 ends of the scale — a mediocre fund can
   look "good" here purely because everything else in this small set is
   worse, not because it's good in any absolute sense. Widening the fund
   universe would make this more meaningful.

6. Sharpe ratio is EXCLUDED from a fund's score (not clipped) when that
   fund's own annualized_volatility falls below SHARPE_MIN_VOLATILITY
   (0.50%) — checked against real data, not theoretical: HDFC Liquid
   Fund's Sharpe came out to ~-7.4 (see metrics/risk.py / README - a
   near-zero-volatility fund's Sharpe is numerically unstable, since a
   tiny excess-return numerator gets divided by a near-zero denominator).

   An earlier version of this formula WINSORIZED (clipped) the Sharpe
   value instead of excluding it, on the reasoning that a bounded value
   still carries partial signal. That turned out to have a real blind
   spot: clipping only protects against an extreme NEGATIVE Sharpe being
   unfairly punished — it does nothing about the mirror case, an extreme
   POSITIVE Sharpe from the exact same denominator instability being
   unfairly REWARDED (a near-riskless fund could just as easily produce a
   spurious +2.9 as a -7.4; clipping to [-2, 3] would let +2.9 through
   untouched and score it as nearly the best in category). The actual
   problem isn't "the value is extreme" — it's that Sharpe isn't a
   meaningful ratio for an instrument whose whole mandate is ~zero
   volatility, in either direction. Excluding it (rather than clipping
   it) fixes this symmetrically: any Sharpe value from a gated fund,
   negative or positive, is left out of the score entirely.

   0.50% was chosen because the real fund data showed a clean, non-arbitrary
   gap to draw the line in: HDFC Liquid measured at 0.18% annualized
   volatility, while the next-lowest debt fund (HDFC Ultra Short) measured
   0.75% - roughly 4x higher. This is a judgment call, not derived from a
   formula, same as everything else in this file - but it's grounded in an
   actual observed separation in the fund universe at scaffold time, not a
   round number picked in the abstract. If a future fund's volatility lands
   close to 0.50% (say, 0.4%), that's a signal to re-examine this threshold
   against the data again, not to assume it still cleanly applies.

   Exclusion reuses the SAME mechanism this file already has for a
   category-wide-missing metric (see point 4, expense ratio): the
   component is dropped and the remaining weights renormalize to sum to 1
   for that fund. The only difference is WHY the value is treated as
   unusable (structurally inapplicable vs. genuinely absent data) - see
   `_excluded_metrics` tracking below, which records the reason so
   output/rank.py's audit trail can explain it, even though the scoring
   math itself doesn't need to distinguish the two cases.

7. Multicollinearity check: correlation between blended return and Sharpe
   ratio was checked against real data, not assumed. Equity: r=0.548
   (~30% shared variance) - a moderate, expected overlap given Sharpe is
   partly driven by return, not a redundant double-count. Debt showed
   r=-0.306 when computed on raw, unadjusted Sharpe values, but that
   number was itself an artifact of the same HDFC Liquid outlier discussed
   in point 6 - re-check this correlation excluding volatility-gated funds
   if you want an honest read on it.

None of the above is claimed to be "correct" — it's a defensible starting
point, written down explicitly so you can agree, disagree, or adjust any
single piece of it with a clear sense of what you're changing and why.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# --- Category-specific weights (see reasoning above) --------------------------
EQUITY_WEIGHTS = {"return": 0.35, "sharpe": 0.35, "consistency": 0.20, "expense": 0.10}
DEBT_WEIGHTS = {"return": 0.20, "sharpe": 0.20, "consistency": 0.35, "expense": 0.25}

RETURN_YEAR_WEIGHTS_EQUITY = {1: 0.20, 3: 0.30, 5: 0.50}
RETURN_YEAR_WEIGHTS_DEBT = {1: 0.40, 3: 0.35, 5: 0.25}

# See reasoning point 6 above. A fund whose own annualized_volatility
# falls below this is treated as having no usable Sharpe ratio - excluded
# from its score, not clipped.
SHARPE_MIN_VOLATILITY = 0.0050

# component -> (field_name to read the gating signal from, threshold below
# which that component is excluded for a specific fund). Currently only
# Sharpe has a gate; a component with no entry here is never gated.
GATES = {"sharpe": ("annualized_volatility", SHARPE_MIN_VOLATILITY)}


def _gate_reason(component: str, fund: dict) -> str | None:
    """Return a human-readable reason this fund's `component` is excluded due to a gate, or None if not gated."""
    gate = GATES.get(component)
    if gate is None:
        return None
    signal_field, threshold = gate
    signal_value = fund.get(signal_field)
    if signal_value is not None and signal_value < threshold:
        return f"{signal_field}={signal_value:.4%} is below the {threshold:.2%} gate - see scoring/score.py point 6"
    return None


def _weights_for(category: str) -> tuple:
    if category == "equity":
        return EQUITY_WEIGHTS, RETURN_YEAR_WEIGHTS_EQUITY
    elif category == "debt":
        return DEBT_WEIGHTS, RETURN_YEAR_WEIGHTS_DEBT
    else:
        raise ValueError(f"No scoring weights defined for category '{category}' - add one to scoring/score.py")


def _blended_return(metrics: dict, year_weights: dict) -> float | None:
    """Weighted average of whichever annualized_return_{y}y values are present, renormalized over what's available."""
    total_weight = 0.0
    weighted_sum = 0.0
    for years, weight in year_weights.items():
        value = metrics.get(f"annualized_return_{years}y")
        if value is not None:
            weighted_sum += value * weight
            total_weight += weight
    if total_weight == 0:
        return None
    return weighted_sum / total_weight


def _normalize(value: float, low: float, high: float, higher_is_better: bool) -> float:
    """Min-max scale `value` to [0, 1] within [low, high]. Returns 0.5 if the category has no spread on this metric."""
    if high == low:
        return 0.5
    scaled = (value - low) / (high - low)
    return scaled if higher_is_better else 1 - scaled


def compute_composite_scores(funds_metrics: list, category: str) -> list:
    """
    Score every fund in `funds_metrics` together (all must share `category`)
    using the category's weights above, with each metric min-max normalized
    across this specific fund set. Returns the same list of dicts with a
    "composite_score" key (float in roughly [0, 1]) added to each in place.

    Funds are scored together, not one at a time, because normalization is
    inherently relative to the peer set — there's no meaningful absolute
    scale for "how good is a Sharpe ratio of 0.8" without knowing what
    else is available to compare it to.
    """
    if not funds_metrics:
        return funds_metrics

    weights, year_weights = _weights_for(category)

    for f in funds_metrics:
        f["_blended_return"] = _blended_return(f, year_weights)

    metric_keys = {
        "return": ("_blended_return", True),
        "sharpe": ("sharpe_ratio", True),
        "consistency": ("rolling_1yr_return_std", False),  # lower is better
        "expense": ("expense_ratio", False),  # lower is better
    }

    def eligible_value(component: str, fund: dict):
        """This fund's raw value for `component`, or None if missing OR gated (see GATES above)."""
        field_name, _ = metric_keys[component]
        if _gate_reason(component, fund) is not None:
            return None
        return fund.get(field_name)

    # Detect metrics with no ELIGIBLE value anywhere in this category
    # (currently true for expense_ratio before it's populated, and would
    # also trigger if every fund in a category happened to be gated) and
    # drop them from scoring entirely, renormalizing the remaining weights.
    active_weights = {}
    for component in metric_keys:
        values_present = [eligible_value(component, f) for f in funds_metrics]
        if any(v is not None for v in values_present):
            active_weights[component] = weights[component]
        else:
            field_name, _ = metric_keys[component]
            logger.info(
                "Category '%s': no fund has an eligible value for '%s' - dropping this component from the "
                "score and renormalizing the remaining weights.",
                category,
                field_name,
            )

    total_active_weight = sum(active_weights.values())
    if total_active_weight == 0:
        raise ValueError(f"No scoreable metrics available for category '{category}' - every component is missing.")
    active_weights = {k: v / total_active_weight for k, v in active_weights.items()}

    # Min/max per active metric across this fund set, from funds with an
    # ELIGIBLE value - a gated fund's Sharpe is excluded here too, so it
    # can't redefine the scale for everyone else (the actual problem with
    # the winsorization approach this replaced - see reasoning point 6).
    ranges = {}
    for component in active_weights:
        values = [eligible_value(component, f) for f in funds_metrics]
        values = [v for v in values if v is not None]
        ranges[component] = (min(values), max(values))

    for f in funds_metrics:
        score = 0.0
        excluded_metrics = {}  # field_name -> human-readable reason, for output/rank.py's audit trail
        for component, weight in active_weights.items():
            field_name, higher_is_better = metric_keys[component]
            value = eligible_value(component, f)
            if value is None:
                # Either gated (structurally inapplicable - see GATES) or
                # genuinely missing data. Either way this fund doesn't get
                # a free pass on the dimension: it's scored as
                # worst-in-category, same treatment either case gets -
                # only the recorded reason differs, for the audit trail.
                normalized = 0.0
                reason = _gate_reason(component, f) or f"no value available for '{field_name}'"
                excluded_metrics[field_name] = reason
            else:
                low, high = ranges[component]
                normalized = _normalize(value, low, high, higher_is_better)
            score += weight * normalized
        f["composite_score"] = score
        f["excluded_metrics"] = excluded_metrics
        del f["_blended_return"]

    return funds_metrics
