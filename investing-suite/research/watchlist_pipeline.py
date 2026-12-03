"""#39 Screener-to-watchlist pipeline: re-runs a screen (any function returning
a list of symbols) on a schedule and diffs against the last saved run so you
only see what changed, not the whole list again."""
from __future__ import annotations

import json
import os
from datetime import date
from typing import Callable


def run_and_diff(screen_fn: Callable[[], list[str]], history_path: str = "watchlist_history.json") -> dict:
    current = sorted(set(screen_fn()))

    history = []
    if os.path.exists(history_path):
        with open(history_path) as f:
            history = json.load(f)

    previous_symbols = set(history[-1]["symbols"]) if history else set()
    added = sorted(set(current) - previous_symbols)
    removed = sorted(previous_symbols - set(current))

    history.append({"date": date.today().isoformat(), "symbols": current})
    with open(history_path, "w") as f:
        json.dump(history, f, indent=2)

    return {"date": date.today().isoformat(), "current_watchlist": current, "added": added, "removed": removed}
