"""
generate_data.py
-----------------
Generates a realistic SYNTHETIC user-behavior-analytics (UBA) dataset that
simulates daily activity logs for a set of employees over several weeks.

Design:
  * Each employee gets a stable "personal baseline" (typical login hour,
    typical file-access volume, typical data-transfer volume, typical
    off-hours/foreign-IP/failed-login rates). Day-to-day activity is drawn
    from that employee's own distribution, so "normal" varies a lot from
    person to person -- exactly the property that makes global thresholds
    a bad fit for this problem (see README).
  * A small number of employees get an injected, clearly-anomalous burst of
    activity in the days immediately before a simulated "resignation" /
    "last day" -- a classic real-world insider data-exfiltration pattern:
    a late-night login, a first-time foreign IP, mass sensitive-file
    access and a huge data transfer, all stacked in a 1-3 day window.

Output: data/uba_logs.csv
"""

import numpy as np
import pandas as pd

RNG_SEED = 42
rng = np.random.default_rng(RNG_SEED)

N_EMPLOYEES = 40
N_DAYS = 63  # 9 weeks
START_DATE = pd.Timestamp("2026-06-01")

ROLES = ["engineer", "finance", "sales", "hr", "it_admin", "support"]
# role -> (sensitive_files mean, files_accessed mean, data_transfer mean MB)
ROLE_PROFILE = {
    "engineer":  dict(files_mu=45, files_sigma=12, sens_mu=3,  sens_sigma=1.5, mb_mu=180, mb_sigma=60),
    "finance":   dict(files_mu=35, files_sigma=10, sens_mu=9,  sens_sigma=3.0, mb_mu=90,  mb_sigma=30),
    "sales":     dict(files_mu=25, files_sigma=8,  sens_mu=2,  sens_sigma=1.0, mb_mu=60,  mb_sigma=25),
    "hr":        dict(files_mu=20, files_sigma=6,  sens_mu=7,  sens_sigma=2.5, mb_mu=50,  mb_sigma=20),
    "it_admin":  dict(files_mu=60, files_sigma=18, sens_mu=12, sens_sigma=4.0, mb_mu=220, mb_sigma=80),
    "support":   dict(files_mu=18, files_sigma=5,  sens_mu=1,  sens_sigma=0.8, mb_mu=40,  mb_sigma=15),
}


def make_employee_profile(emp_id, role):
    prof = ROLE_PROFILE[role]
    # personal login-hour center: most people cluster around 8-10am, with
    # individual variation (some are early birds, some late starters)
    login_hour_mu = rng.normal(9.0, 1.1)
    login_hour_sigma = abs(rng.normal(0.6, 0.2)) + 0.2
    return dict(
        employee_id=emp_id,
        role=role,
        login_hour_mu=login_hour_mu,
        login_hour_sigma=login_hour_sigma,
        files_mu=max(5, rng.normal(prof["files_mu"], prof["files_sigma"] * 0.3)),
        files_sigma=prof["files_sigma"],
        sens_mu=max(0.2, rng.normal(prof["sens_mu"], prof["sens_sigma"] * 0.3)),
        sens_sigma=prof["sens_sigma"],
        mb_mu=max(5, rng.normal(prof["mb_mu"], prof["mb_sigma"] * 0.3)),
        mb_sigma=prof["mb_sigma"],
        off_hours_rate=abs(rng.normal(0.04, 0.03)),   # most people rarely work off-hours
        foreign_ip_rate=0.0,                            # baseline: essentially never travels
        failed_login_rate=abs(rng.normal(0.03, 0.02)),
    )


def simulate_day(profile, day_idx, date):
    """Simulate one normal day of activity for an employee."""
    # login hour (can be off-hours occasionally)
    is_off_hours = rng.random() < profile["off_hours_rate"]
    if is_off_hours:
        # off-hours: very early morning or late night
        hour = rng.choice([rng.uniform(0, 5), rng.uniform(22, 24)])
    else:
        hour = np.clip(rng.normal(profile["login_hour_mu"], profile["login_hour_sigma"]), 5, 21)

    files_accessed = max(0, int(rng.normal(profile["files_mu"], profile["files_sigma"])))
    sensitive_files = int(np.clip(rng.normal(profile["sens_mu"], profile["sens_sigma"]), 0, None))
    sensitive_files = min(sensitive_files, files_accessed)  # can't exceed total accessed
    data_mb = max(0.5, rng.normal(profile["mb_mu"], profile["mb_sigma"]))
    foreign_ip = rng.random() < profile["foreign_ip_rate"]
    failed_logins = np.random.poisson(profile["failed_login_rate"] * 3)

    # days_since_last_login: normally ~1 (logs in daily), occasionally a gap
    # (weekend / day off) handled by caller via last-login tracking.

    return dict(
        date=date,
        login_hour=round(float(hour), 2),
        files_accessed_count=files_accessed,
        sensitive_files_accessed_count=int(sensitive_files),
        data_transferred_mb=round(float(data_mb), 1),
        off_hours_access=bool(is_off_hours),
        foreign_ip_login=bool(foreign_ip),
        failed_login_attempts=int(failed_logins),
    )


def inject_exfiltration_burst(rows, profile, burst_len=2):
    """
    Overwrite the last `burst_len` rows of an employee's activity with a
    classic pre-resignation data-exfiltration pattern:
      - very late-night login (e.g. ~2am)
      - first-time foreign IP login
      - mass access to sensitive files (multiples of personal baseline)
      - huge data transfer volume (multiples of personal baseline)
      - elevated failed login attempts (fumbling with unfamiliar systems / VPN)
    """
    for i in range(1, burst_len + 1):
        row = rows[-i]
        row["login_hour"] = round(float(rng.uniform(1.0, 3.5)), 2)
        row["off_hours_access"] = True
        row["foreign_ip_login"] = True
        row["files_accessed_count"] = int(profile["files_mu"] * rng.uniform(4, 7))
        row["sensitive_files_accessed_count"] = int(
            max(profile["sens_mu"] * rng.uniform(6, 12), 15)
        )
        row["sensitive_files_accessed_count"] = min(
            row["sensitive_files_accessed_count"], row["files_accessed_count"]
        )
        row["data_transferred_mb"] = round(
            float(profile["mb_mu"] * rng.uniform(5, 9) + rng.uniform(200, 500)), 1
        )
        row["failed_login_attempts"] = int(rng.integers(2, 6))
        row["is_planted_anomaly"] = True
    return rows


def main():
    employees = []
    emp_roles = rng.choice(ROLES, size=N_EMPLOYEES, replace=True)
    for i in range(N_EMPLOYEES):
        emp_id = f"E{i+1:03d}"
        employees.append(make_employee_profile(emp_id, emp_roles[i]))

    dates = [START_DATE + pd.Timedelta(days=d) for d in range(N_DAYS)]

    # Choose a handful of employees to receive a planted exfiltration burst,
    # anchored right before a simulated resignation date.
    anomalous_employee_idxs = rng.choice(N_EMPLOYEES, size=4, replace=False)
    weekday_indices = [d for d in range(N_DAYS) if dates[d].weekday() < 5]
    resignation_info = {}
    for idx in anomalous_employee_idxs:
        # resignation date somewhere in the back half of the window, leaving
        # room for a burst just before it -- must land on a simulated workday
        candidates = [d for d in weekday_indices if d >= N_DAYS - 10 and d <= N_DAYS - 2]
        res_day = int(rng.choice(candidates))
        resignation_info[employees[idx]["employee_id"]] = dates[res_day]

    all_rows = []
    for profile in employees:
        emp_id = profile["employee_id"]
        rows = []
        last_login_day = None
        # weekdays only, with occasional random day off (simulates realistic gaps)
        workdays = [d for d in range(N_DAYS) if dates[d].weekday() < 5]
        skip_mask = rng.random(len(workdays)) < 0.06  # ~6% random days off

        res_date = resignation_info.get(emp_id)
        res_day_idx = None
        if res_date is not None:
            res_day_idx = [d for d in workdays if dates[d] == res_date][0]

        for wi, day_idx in enumerate(workdays):
            if skip_mask[wi]:
                continue
            date = dates[day_idx]
            rec = simulate_day(profile, day_idx, date)
            rec["employee_id"] = emp_id
            rec["role"] = profile["role"]
            rec["is_planted_anomaly"] = False
            if last_login_day is None:
                rec["days_since_last_login"] = 1
            else:
                rec["days_since_last_login"] = day_idx - last_login_day
            last_login_day = day_idx
            rows.append(rec)

        # Inject the exfiltration burst for chosen employees: overwrite the
        # 2 activity records immediately preceding (and including) their
        # resignation date.
        if res_day_idx is not None:
            # find indices of rows on/just before res_day_idx
            burst_target_positions = [
                j for j, r in enumerate(rows) if r["date"] <= dates[res_day_idx]
            ][-2:]
            burst_rows = [rows[j] for j in burst_target_positions]
            inject_exfiltration_burst(burst_rows, profile, burst_len=len(burst_rows))

        all_rows.extend(rows)

    df = pd.DataFrame(all_rows)
    cols = [
        "employee_id", "role", "date", "login_hour", "days_since_last_login",
        "files_accessed_count", "sensitive_files_accessed_count",
        "data_transferred_mb", "off_hours_access", "foreign_ip_login",
        "failed_login_attempts", "is_planted_anomaly",
    ]
    df = df[cols].sort_values(["employee_id", "date"]).reset_index(drop=True)

    out_path = "data/uba_logs.csv"
    df.to_csv(out_path, index=False)
    n_anom = df["is_planted_anomaly"].sum()
    print(f"Wrote {len(df)} employee-day records for {N_EMPLOYEES} employees to {out_path}")
    print(f"Planted anomalous employee-day records: {n_anom}")
    print("Planted anomaly employee_ids and resignation dates:")
    for emp_id, res_date in resignation_info.items():
        print(f"  {emp_id}: resignation ~{res_date.date()}")


if __name__ == "__main__":
    main()
