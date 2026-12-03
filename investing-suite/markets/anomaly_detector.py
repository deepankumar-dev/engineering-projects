"""#24 Market anomaly detector: flags statistically unusual volume and price
moves using rolling z-scores — a standard, auditable approach for "possible
manipulation" flags (definitive detection would need order-flow/broker data)."""
from __future__ import annotations

import pandas as pd


def zscore(series: pd.Series, window: int = 20) -> pd.Series:
    """Z-score of each point against the PRECEDING window, excluding itself —
    including the point in its own baseline would let it drag the mean/std up
    with it, capping the detectable score near sqrt(window-1) regardless of
    how extreme the spike actually is."""
    baseline = series.shift(1)
    rolling_mean = baseline.rolling(window).mean()
    rolling_std = baseline.rolling(window).std()
    return (series - rolling_mean) / rolling_std.replace(0, pd.NA)


def detect_anomalies(df: pd.DataFrame, volume_z_threshold: float = 3.0,
                      price_z_threshold: float = 3.0, window: int = 20) -> pd.DataFrame:
    out = df.copy()
    price_return = df["close"].pct_change()
    out["volume_zscore"] = zscore(df["volume"], window)
    out["price_return_zscore"] = zscore(price_return, window)
    out["volume_anomaly"] = out["volume_zscore"].abs() >= volume_z_threshold
    out["price_anomaly"] = out["price_return_zscore"].abs() >= price_z_threshold
    out["anomaly"] = out["volume_anomaly"] | out["price_anomaly"]
    return out
