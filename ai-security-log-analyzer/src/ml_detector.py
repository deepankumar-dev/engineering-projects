"""Isolation Forest anomaly detector over the 5-minute-bucket features.

Trained on ALL traffic (unsupervised — Isolation Forest doesn't need clean
labels to work) and flags the buckets it scores most anomalous. Writes
results through the same RuleHit interface the rule engine uses, so alerts
from both paths land in one table.
"""
from __future__ import annotations

from sklearn.ensemble import IsolationForest

from src.features import FEATURE_COLUMNS, build_features
from src.rules import RuleHit

CONTAMINATION = 0.03  # expect ~3% of 5-minute buckets to be anomalous
RANDOM_STATE = 42


def detect_ml_anomalies(events: list, contamination: float = CONTAMINATION) -> list[RuleHit]:
    df = build_features(events)
    if len(df) < 10:
        return []

    X = df[FEATURE_COLUMNS].values
    model = IsolationForest(contamination=contamination, random_state=RANDOM_STATE, n_estimators=200)
    df["anomaly_score"] = -model.fit(X).score_samples(X)  # higher = more anomalous
    df["is_anomaly"] = model.predict(X) == -1

    hits = []
    for _, row in df[df["is_anomaly"]].iterrows():
        hits.append(
            RuleHit(
                rule_name="ml_anomaly",
                source_ip=row["source_ip"],
                window_start=row["bucket_start"].to_pydatetime(),
                window_end=row["bucket_start"].to_pydatetime(),
                evidence_event_ids=row["event_ids"],
                severity="medium",
                detail=(
                    f"Isolation Forest flagged {row['attempts']} attempts from {row['source_ip']} "
                    f"(failure_ratio={row['failure_ratio']:.2f}, distinct_users={row['distinct_users']}, "
                    f"score={row['anomaly_score']:.3f})"
                ),
            )
        )
    return hits
