"""Turn raw events into per-IP, per-5-minute-bucket feature rows for the ML detector."""
from __future__ import annotations

from collections import defaultdict

import pandas as pd

BUCKET_MINUTES = 5


def _bucket(ts) -> pd.Timestamp:
    ts = pd.Timestamp(ts)
    floored_minute = (ts.minute // BUCKET_MINUTES) * BUCKET_MINUTES
    return ts.replace(minute=floored_minute, second=0, microsecond=0)


def build_features(events: list) -> pd.DataFrame:
    """Return one row per (source_ip, time bucket) with 5 behavioral features:

    attempts, failure_ratio, distinct_users, mean_gap_seconds, night_fraction
    """
    groups = defaultdict(list)
    for e in events:
        key = (e.source_ip, _bucket(e.timestamp))
        groups[key].append(e)

    rows = []
    for (ip, bucket), bucket_events in groups.items():
        bucket_events.sort(key=lambda e: e.timestamp)
        attempts = len(bucket_events)
        failures = sum(1 for e in bucket_events if not e.success)
        failure_ratio = failures / attempts if attempts else 0.0
        distinct_users = len({e.username for e in bucket_events})

        if attempts > 1:
            gaps = [
                (bucket_events[i + 1].timestamp - bucket_events[i].timestamp).total_seconds()
                for i in range(attempts - 1)
            ]
            mean_gap = sum(gaps) / len(gaps)
        else:
            mean_gap = float(BUCKET_MINUTES * 60)

        night_fraction = sum(1 for e in bucket_events if e.timestamp.hour < 6 or e.timestamp.hour >= 22) / attempts

        rows.append(
            {
                "source_ip": ip,
                "bucket_start": bucket,
                "attempts": attempts,
                "failure_ratio": failure_ratio,
                "distinct_users": distinct_users,
                "mean_gap_seconds": mean_gap,
                "night_fraction": night_fraction,
                "event_ids": [e.id for e in bucket_events],
            }
        )

    return pd.DataFrame(rows)


FEATURE_COLUMNS = ["attempts", "failure_ratio", "distinct_users", "mean_gap_seconds", "night_fraction"]
