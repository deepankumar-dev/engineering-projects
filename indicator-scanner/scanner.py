"""Runs every rule against every symbol's indicator-enriched data and collects alerts.
Designed to scale to thousands of symbols: each symbol is independent, so the
scan loop can be trivially parallelized (see run_parallel)."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

import pandas as pd
import yfinance as yf

from indicators import compute_all
from rules import RULES

logger = logging.getLogger("indicator_scanner")


@dataclass
class Alert:
    symbol: str
    rule: str


def fetch_history(symbol: str, period: str = "1y") -> pd.DataFrame:
    df = yf.download(symbol, period=period, progress=False, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [c.lower() for c in df.columns]
    return df[["open", "high", "low", "close", "volume"]]


def scan_symbol(symbol: str, df: pd.DataFrame | None = None) -> list[Alert]:
    if df is None:
        df = fetch_history(symbol)
    if len(df) < 60:
        return []
    enriched = compute_all(df)
    alerts = []
    for name, rule_fn in RULES.items():
        try:
            if rule_fn(enriched):
                alerts.append(Alert(symbol=symbol, rule=name))
        except Exception:
            logger.exception("Rule %s failed for %s", name, symbol)
    return alerts


def run_parallel(symbols: list[str], max_workers: int = 10) -> list[Alert]:
    """Scan many symbols concurrently (network-bound downloads benefit from threads)."""
    all_alerts: list[Alert] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(scan_symbol, s): s for s in symbols}
        for fut in as_completed(futures):
            symbol = futures[fut]
            try:
                all_alerts.extend(fut.result())
            except Exception:
                logger.exception("Scan failed for %s", symbol)
    return all_alerts
