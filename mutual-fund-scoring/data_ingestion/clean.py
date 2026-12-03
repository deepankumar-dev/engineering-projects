"""
NAV data cleaning: four different repair strategies for four different
classes of problems flagged by validate_nav_history (see fetch.py).

  - ISOLATED POINT ERRORS - a literal NAV=0.0, or a single wrong-value day
    that reverts back close to its prior level on the very next few
    observations - are single-row data-entry mistakes. The right fix is to
    replace just that value via linear interpolation from its immediate
    neighbors, not to discard the surrounding good data around it.

  - KNOWN SPLITS - a corporate action (e.g. a face-value change) with a
    verified, official ratio - are not guessed at from the data at all.
    See apply_known_splits() and config.settings.KNOWN_SPLITS: pre-split
    NAV is divided by the known ratio, preserving full history instead of
    discarding it (the standard "split-adjusted price series" approach).

  - PEER-CORROBORATED MOVES - a large move that a PEER fund tracking the
    same underlying asset also shows, around the same date - is real
    market volatility, not a data problem. Left completely unmodified.
    This exists because a single fund's NAV series can't tell you on its
    own whether a big jump is a data error or a real event; two silver
    ETFs both dropping ~30% the same week is exactly the kind of thing a
    lone reversion/persistence heuristic can misjudge (see below) but a
    peer comparison settles immediately.

  - AMBIGUOUS DISCONTINUITIES - everything left over: not a known split,
    not corroborated by any peer, and doesn't CONFIDENTLY revert or
    CONFIDENTLY persist under the heuristics below. Left completely
    unmodified and flagged prominently for manual review. This is
    deliberate: silently "correcting" an ambiguous case is worse than
    leaving it alone, because you lose the ability to even notice a
    correction happened. An earlier version of this module auto-classified
    every non-persistent move as "reverted -> interpolate", which turned
    out to be wrong for a real ~30% single-day silver-market crash whose
    reversion ratio happened to land right at the tolerance boundary -
    interpolating it would have erased a real, large, legitimate market
    move. That failure is why this bucket exists now.

Only what's left after known-split adjustment and peer-corroboration gets
run through the reversion/persistence heuristic - see `clean_nav_history`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from config.settings import KNOWN_SPLITS
from data_ingestion.fetch import DISCONTINUITY_THRESHOLD

# How many rows before/after a flagged move to average when checking for a
# CONFIDENT reversion (isolated error) or a CONFIDENT sustained shift
# (structural break). Deliberately short - just enough to smooth day-to-day
# noise around the event itself.
REVERSION_LOOKAROUND_ROWS = 5
# A longer window used to double-check that a sustained shift is actually
# stable at its new level (not still trending, which would suggest an
# ongoing event rather than a settled one-time break).
PERSISTENCE_LOOKAROUND_ROWS = 15

# Tight on purpose (was 0.30 in an earlier version - see module docstring
# for why that was too loose). A ratio has to land within +-15% of 1.0 to
# be called a CONFIDENT reversion; anything outside that but not clearly
# persistent either falls into the ambiguous bucket instead of being
# guessed at.
REVERSION_TOLERANCE = 0.15
# How close the short- and long-window ratios have to be to each other
# (as a fraction) to call a sustained shift "stable" rather than still-moving.
PERSISTENCE_CONSISTENCY = 0.15

# Peer-corroboration window: how many calendar days around an event date to
# look at a peer fund's own move, and how big that peer move has to be
# (in the same direction) to count as corroborating a real market event.
PEER_WINDOW_DAYS = 3
PEER_MIN_MAGNITUDE = 0.10


@dataclass
class CleaningReport:
    scheme_code: int
    interpolated_dates: list = field(default_factory=list)
    corroborated_dates: list = field(default_factory=list)
    ambiguous_dates: list = field(default_factory=list)
    structural_break_date: pd.Timestamp | None = None
    clean_from_date: pd.Timestamp | None = None
    notes: list = field(default_factory=list)

    def summary(self) -> str:
        lines = [f"[{self.scheme_code}] cleaning:"]
        if self.interpolated_dates:
            lines.append(
                f"  interpolated isolated bad point(s): {[str(d.date()) for d in self.interpolated_dates]}"
            )
        if self.corroborated_dates:
            lines.append(
                f"  peer-corroborated real market move(s), left unmodified: "
                f"{[str(d.date()) for d in self.corroborated_dates]}"
            )
        if self.ambiguous_dates:
            lines.append(
                f"  AMBIGUOUS discontinuit{'y' if len(self.ambiguous_dates) == 1 else 'ies'} - left "
                f"unmodified, MANUAL REVIEW recommended: {[str(d.date()) for d in self.ambiguous_dates]}"
            )
        if self.structural_break_date is not None:
            lines.append(
                f"  structural break detected at {self.structural_break_date.date()} - "
                f"data before {self.clean_from_date.date()} excluded from metric calculations"
            )
        if not any(
            (self.interpolated_dates, self.corroborated_dates, self.ambiguous_dates, self.structural_break_date)
        ):
            lines.append("  no issues found - used as-is")
        for note in self.notes:
            lines.append(f"  - {note}")
        return "\n".join(lines)


def apply_known_splits(df: pd.DataFrame, scheme_code: int, known_splits: dict | None = None) -> tuple:
    """
    Adjust pre-split NAV for any OFFICIALLY VERIFIED split registered in
    config.settings.KNOWN_SPLITS (or the `known_splits` override, mainly
    for tests). Returns (adjusted_df, notes). Does not mutate `df`.

    Unlike the reversion/persistence heuristic below, this never guesses -
    it only acts on a split whose ratio and date were looked up and
    verified against a real source (see KNOWN_SPLITS's entries for
    example sourcing). Every NAV before the split date is divided by the
    ratio, so the full history survives - including any genuine market
    movement that happened to land on the same date as the split (see
    KNOWN_SPLITS's Groww Silver ETF entry for a worked example: a raw
    ~10.4x jump against a known 10.0x split ratio leaves a real ~4%
    residual move intact rather than discarding it).
    """
    known_splits = known_splits if known_splits is not None else KNOWN_SPLITS
    entries = known_splits.get(scheme_code, [])
    if not entries:
        return df, []

    df = df.copy().reset_index(drop=True)
    notes = []
    for entry in entries:
        split_date = pd.Timestamp(entry["split_date"])
        ratio = entry["ratio"]
        mask = df["date"] < split_date
        df.loc[mask, "nav"] = df.loc[mask, "nav"] / ratio
        notes.append(
            f"Applied known {ratio}:1 split adjustment for dates before {split_date.date()} - pre-split "
            f"NAV divided by {ratio}, full history preserved rather than cut. Source: "
            f"{entry.get('source', 'manually verified, see config.settings.KNOWN_SPLITS')}"
        )
    return df, notes


def _nearby_level(df: pd.DataFrame, position: int, look_back: bool, n: int) -> float | None:
    """Average NAV over up to `n` rows immediately before (look_back=True) or after `position`."""
    if look_back:
        window = df["nav"].iloc[max(0, position - n): position]
    else:
        window = df["nav"].iloc[position + 1: position + 1 + n]
    window = window[window > 0]
    if window.empty:
        return None
    return window.mean()


def _peer_corroborates(event_date: pd.Timestamp, event_is_drop: bool, peer_dfs: list) -> bool:
    """
    Check whether any peer fund (same asset_class - see config.settings.Fund)
    shows a comparably large move, in the same direction, within
    PEER_WINDOW_DAYS of `event_date`. If so, this is real market activity
    shared across instruments tracking the same asset, not a fund-specific
    data problem.
    """
    for peer_df in peer_dfs:
        dates = peer_df["date"]
        mask = (dates >= event_date - pd.Timedelta(days=PEER_WINDOW_DAYS)) & (
            dates <= event_date + pd.Timedelta(days=PEER_WINDOW_DAYS)
        )
        window = peer_df.loc[mask, "nav"]
        if len(window) < 2:
            continue
        peer_ratio = window.iloc[-1] / window.iloc[0]
        peer_is_drop = peer_ratio < 1
        if peer_is_drop == event_is_drop and abs(peer_ratio - 1) >= PEER_MIN_MAGNITUDE:
            return True
    return False


def clean_nav_history(df: pd.DataFrame, scheme_code: int, peer_dfs: list | None = None) -> tuple:
    """
    Full cleaning pipeline: known-split adjustment, then non-positive-NAV
    repair, then peer-corroboration / reversion / persistence / ambiguous
    classification of any remaining large single-day moves. Returns
    (cleaned_df, CleaningReport). Does not mutate the input `df`.

    `peer_dfs` - NAV DataFrames for other funds tracking the SAME underlying
    asset (see config.settings.Fund.asset_class) - is optional and defaults
    to no peer-corroboration check, which is correct for equity/debt funds
    (two different companies aren't "the same asset"). IMPORTANT: peers
    must already be split-adjusted by the caller (e.g. by calling
    apply_known_splits on each one first) - this function only applies
    known-split adjustment to its OWN `df`, not to `peer_dfs`, since a
    peer's own unadjusted split could otherwise be mistaken for a
    corroborating market move. See run_holdings_snapshot.py for the
    correct two-phase pattern: adjust every fund for known splits first,
    then build peer groups from the adjusted data.
    """
    df, split_notes = apply_known_splits(df, scheme_code)
    df = df.reset_index(drop=True)
    report = CleaningReport(scheme_code=scheme_code)
    report.notes.extend(split_notes)

    adjusted_peer_dfs = list(peer_dfs or [])

    # --- Step 1: a literal non-positive NAV is always an isolated error - a
    # fund NAV can never legitimately be <= 0, so no reversion check is
    # needed to know this one's a data error rather than a real event.
    bad_mask = df["nav"] <= 0
    if bad_mask.any():
        bad_dates = df.loc[bad_mask, "date"].tolist()
        df.loc[bad_mask, "nav"] = None
        df["nav"] = df["nav"].interpolate(method="linear", limit_direction="both")
        report.interpolated_dates.extend(bad_dates)
        report.notes.append(
            f"{len(bad_dates)} non-positive NAV value(s) replaced via linear interpolation from neighboring days"
        )

    # --- Step 2: classify any remaining large single-day moves ---
    daily_pct_change = df["nav"].pct_change(fill_method=None).abs()
    discontinuity_positions = df.index[daily_pct_change > DISCONTINUITY_THRESHOLD].tolist()

    structural_break_dates = []
    for pos in discontinuity_positions:
        event_date = df.loc[pos, "date"]
        if event_date in report.interpolated_dates:
            continue  # already resolved in step 1

        raw_ratio = df.loc[pos, "nav"] / df.loc[pos - 1, "nav"] if pos > 0 else None

        if raw_ratio is not None and adjusted_peer_dfs and _peer_corroborates(event_date, raw_ratio < 1, adjusted_peer_dfs):
            report.corroborated_dates.append(event_date)
            report.notes.append(
                f"{event_date.date()}: large move also seen in a peer fund tracking the same asset around "
                f"the same date - real market event, left unmodified"
            )
            continue

        pre_level = _nearby_level(df, pos, look_back=True, n=REVERSION_LOOKAROUND_ROWS)
        post_level_short = _nearby_level(df, pos, look_back=False, n=REVERSION_LOOKAROUND_ROWS)
        if pre_level is None or post_level_short is None:
            report.ambiguous_dates.append(event_date)
            report.notes.append(
                f"{event_date.date()}: could not be classified (not enough neighboring data) - left "
                f"unmodified, treat any metric spanning it with caution"
            )
            continue

        short_ratio = post_level_short / pre_level
        reverted = (1 - REVERSION_TOLERANCE) <= short_ratio <= (1 + REVERSION_TOLERANCE)

        if reverted:
            df.loc[pos, "nav"] = None
            df["nav"] = df["nav"].interpolate(method="linear", limit_direction="both")
            report.interpolated_dates.append(event_date)
            report.notes.append(
                f"{event_date.date()}: isolated spike (ratio={short_ratio:.2f}, reverted afterward) - interpolated"
            )
            continue

        post_level_long = _nearby_level(df, pos, look_back=False, n=PERSISTENCE_LOOKAROUND_ROWS)
        persistent = False
        if post_level_long is not None:
            long_ratio = post_level_long / pre_level
            stable_at_new_level = abs(long_ratio - short_ratio) <= PERSISTENCE_CONSISTENCY * abs(short_ratio)
            still_far_from_one = not ((1 - REVERSION_TOLERANCE) <= long_ratio <= (1 + REVERSION_TOLERANCE))
            persistent = stable_at_new_level and still_far_from_one

        if persistent:
            structural_break_dates.append(event_date)
        else:
            report.ambiguous_dates.append(event_date)
            report.notes.append(
                f"{event_date.date()}: discontinuity (ratio={short_ratio:.2f}) did not clearly revert or "
                f"clearly persist, and no peer corroboration was available - AMBIGUOUS, left unmodified. "
                f"Manually verify before trusting any metric spanning this date."
            )

    if structural_break_dates:
        # If more than one break is found, only the most recent one defines
        # the fund's current regime - data before earlier breaks would be
        # excluded anyway once we cut at the latest one.
        latest_break = max(structural_break_dates)
        report.structural_break_date = latest_break
        report.clean_from_date = latest_break
        report.notes.append(
            f"Data before {latest_break.date()} excluded from metric calculations due to a structural "
            f"break with no known split ratio and no peer corroboration (e.g. an unverified face-value "
            f"redenomination) - the NAV values themselves weren't wrong, but a metric spanning the jump "
            f"would be meaningless. If you can verify an official split ratio for this, add it to "
            f"config.settings.KNOWN_SPLITS instead - that preserves the history rather than cutting it."
        )
        df = df[df["date"] >= latest_break].reset_index(drop=True)

    return df, report
