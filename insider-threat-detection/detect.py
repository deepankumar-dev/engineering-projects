"""
detect.py
---------
Insider-threat anomaly detection over UBA-style employee activity logs.

Approach (see README.md for the full rationale):
  1. Feature engineering is done RELATIVE TO EACH EMPLOYEE'S OWN HISTORY,
     not the global population. "Normal" varies hugely from person to
     person (an IT admin touching 40 sensitive files a day is routine; a
     support rep doing the same is alarming). We compute robust per-employee
     baselines (median + MAD) and express each day's activity as a
     deviation from that employee's personal baseline.
  2. We then train a single, global Isolation Forest on these
     employee-relative features. This gets the best of both worlds:
     one well-regularized model (per-employee models would badly
     overfit on ~40 data points each) that still judges every employee
     against their OWN normal, because the features themselves are
     already person-relative.
  3. Isolation Forest is unsupervised, which is the right tool here:
     insider-threat incidents are rare and we have no reliable ground-truth
     labels in the real world (see README "why unsupervised").
  4. Each flagged record is explained in plain language: which features
     deviated, by how much (in personal-baseline terms), and any binary
     red flags (off-hours, first-time-foreign-IP, failed logins).

Output: output/ranked_anomalies.csv + a printed top-N report.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

DATA_PATH = "data/uba_logs.csv"
OUT_PATH = "output/ranked_anomalies.csv"
TOP_N = 15
RANDOM_STATE = 42


def robust_baseline(series):
    """Median + MAD (median absolute deviation), robust to a handful of
    extreme days -- unlike mean/std, a few injected anomalies won't drag
    the 'normal' estimate toward themselves."""
    median = series.median()
    mad = (series - median).abs().median()
    # scale MAD to be comparable to std under normality; floor to avoid div/0
    mad_scaled = max(mad * 1.4826, 1e-6)
    return median, mad_scaled


def add_employee_relative_features(df):
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["employee_id", "date"]).reset_index(drop=True)

    feature_cols = [
        "login_hour", "files_accessed_count", "sensitive_files_accessed_count",
        "data_transferred_mb",
    ]

    baselines = {}  # employee_id -> {feature: (median, mad_scaled)}
    for emp_id, grp in df.groupby("employee_id"):
        baselines[emp_id] = {}
        for col in feature_cols:
            baselines[emp_id][col] = robust_baseline(grp[col])
        # historical foreign-ip rate BEFORE this point is used to flag
        # "first-time foreign ip" -- approximate using overall employee
        # foreign-ip rate excluding a small allowance, since this is a
        # batch (not streaming) analysis
        baselines[emp_id]["foreign_ip_rate"] = grp["foreign_ip_login"].mean()
        baselines[emp_id]["off_hours_rate"] = grp["off_hours_access"].mean()

    for col in feature_cols:
        z_col = f"z_{col}"
        med_arr, mad_arr = [], []
        for emp_id in df["employee_id"]:
            m, s = baselines[emp_id][col]
            med_arr.append(m)
            mad_arr.append(s)
        df[f"_median_{col}"] = med_arr
        df[f"_mad_{col}"] = mad_arr
        df[z_col] = (df[col] - df[f"_median_{col}"]) / df[f"_mad_{col}"]

    # pct above personal baseline (for human-readable explanations)
    for col in feature_cols:
        med = df[f"_median_{col}"]
        with np.errstate(divide="ignore", invalid="ignore"):
            pct = np.where(med > 0, (df[col] - med) / med * 100.0, np.nan)
        df[f"pct_above_baseline_{col}"] = pct

    # "first time foreign ip": employee's historical rate was very low but
    # this record has foreign_ip_login True
    df["employee_foreign_ip_rate"] = df["employee_id"].map(
        lambda e: baselines[e]["foreign_ip_rate"]
    )
    df["first_time_foreign_ip"] = df["foreign_ip_login"] & (df["employee_foreign_ip_rate"] < 0.05)

    df["employee_off_hours_rate"] = df["employee_id"].map(
        lambda e: baselines[e]["off_hours_rate"]
    )
    df["unusual_off_hours"] = df["off_hours_access"] & (df["employee_off_hours_rate"] < 0.15)

    return df


MODEL_FEATURES = [
    "z_login_hour", "z_files_accessed_count", "z_sensitive_files_accessed_count",
    "z_data_transferred_mb", "off_hours_access", "foreign_ip_login",
    "failed_login_attempts", "first_time_foreign_ip",
]


def train_and_score(df):
    X = df[MODEL_FEATURES].astype(float).values
    model = IsolationForest(
        n_estimators=300,
        contamination="auto",
        max_samples="auto",
        random_state=RANDOM_STATE,
    )
    model.fit(X)
    # lower score_samples => more anomalous. We flip sign so higher = more anomalous.
    raw_scores = model.score_samples(X)
    df = df.copy()
    df["anomaly_score"] = -raw_scores  # higher = more anomalous
    df["iforest_label"] = model.predict(X)  # -1 anomaly, 1 normal
    return df


def explain_row(row):
    reasons = []
    for col, label in [
        ("data_transferred_mb", "data transfer"),
        ("sensitive_files_accessed_count", "sensitive-file access"),
        ("files_accessed_count", "total file access"),
    ]:
        pct = row[f"pct_above_baseline_{col}"]
        z = row[f"z_{col}"]
        if pd.notna(pct) and z > 2.5:
            reasons.append(f"{pct:+.0f}% vs personal baseline for {label} (z={z:.1f})")
    if row["unusual_off_hours"]:
        reasons.append(f"off-hours login at {row['login_hour']:.1f}h (rare for this employee)")
    if row["first_time_foreign_ip"]:
        reasons.append("first-time foreign IP login")
    if row["failed_login_attempts"] >= 2:
        reasons.append(f"{int(row['failed_login_attempts'])} failed login attempts")
    z_hour = row["z_login_hour"]
    if abs(z_hour) > 2.5 and not row["unusual_off_hours"]:
        reasons.append(f"login hour {row['login_hour']:.1f}h far from personal norm (z={z_hour:.1f})")
    if not reasons:
        reasons.append("mild multi-factor deviation from personal baseline")
    return "; ".join(reasons)


def main():
    df = pd.read_csv(DATA_PATH)
    df = add_employee_relative_features(df)
    df = train_and_score(df)
    df["explanation"] = df.apply(explain_row, axis=1)

    ranked = df.sort_values("anomaly_score", ascending=False).reset_index(drop=True)
    ranked.insert(0, "rank", ranked.index + 1)

    out_cols = [
        "rank", "employee_id", "role", "date", "anomaly_score", "iforest_label",
        "is_planted_anomaly", "login_hour", "files_accessed_count",
        "sensitive_files_accessed_count", "data_transferred_mb",
        "off_hours_access", "foreign_ip_login", "failed_login_attempts",
        "explanation",
    ]
    ranked[out_cols].to_csv(OUT_PATH, index=False)

    n_planted = int(df["is_planted_anomaly"].sum())
    top = ranked.head(TOP_N)
    n_planted_in_top = int(top["is_planted_anomaly"].sum())

    print("=" * 100)
    print(f"Insider Threat Detection - Ranked Anomaly Report (top {TOP_N} of {len(ranked)} employee-days)")
    print("=" * 100)
    for _, row in top.iterrows():
        flag = " *** PLANTED ANOMALY ***" if row["is_planted_anomaly"] else ""
        print(f"\n#{int(row['rank'])}  {row['employee_id']} ({row['role']})  {row['date'].date() if hasattr(row['date'],'date') else row['date']}  "
              f"score={row['anomaly_score']:.3f}{flag}")
        print(f"     {row['explanation']}")

    print("\n" + "=" * 100)
    print(f"Summary: {n_planted} planted anomalous employee-days in the full dataset "
          f"({len(df)} total records).")
    print(f"         {n_planted_in_top}/{n_planted} planted anomalies appear in the top {TOP_N} "
          f"ranked results.")

    # sanity check: how far down the ranking is the worst-ranked planted anomaly?
    planted_ranks = ranked.loc[ranked["is_planted_anomaly"], "rank"].tolist()
    print(f"         Ranks of all planted anomalies: {sorted(planted_ranks)}")

    normal_in_top = top.loc[~top["is_planted_anomaly"]]
    print(f"         {len(normal_in_top)} non-planted records also appear in top {TOP_N} "
          f"(worth analyst review, but not necessarily false positives -- see README).")
    print(f"\nFull ranked results written to {OUT_PATH}")


if __name__ == "__main__":
    main()
