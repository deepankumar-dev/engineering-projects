"""
Disk Failure Early-Warning System
Reads SMART-equivalent wear data, in order of preference:
  1. smartmontools' `smartctl` (most detailed, if installed)
  2. Windows' built-in Get-StorageReliabilityCounter (works cross-vendor for
     both SATA and NVMe without installing anything — but needs Administrator)
  3. Legacy MSStorageDriver_FailurePredictStatus WMI class (coarse, ATA-era)
Stores readings over time in a local SQLite DB, fits a trend on key wear
attributes, and warns before the drive is predicted to fail.
"""
import argparse
import datetime as dt
import json
import os
import platform
import shutil
import sqlite3
import subprocess

import numpy as np

# Prevents spawned console subprocesses (smartctl, powershell) from
# attaching a visible console window. Without this, running under Task
# Scheduler (no interactive desktop session, as the README recommends for
# this tool) can cause a console control event to propagate and kill this
# whole process with STATUS_CONTROL_C_EXIT — it would then silently fail
# every scheduled run despite working fine interactively.
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "smart_history.db")

# SMART attribute IDs worth trending (works for both SSD and HDD).
WATCH_ATTRS = {
    5: "Reallocated_Sector_Ct",
    9: "Power_On_Hours",
    187: "Reported_Uncorrect",
    197: "Current_Pending_Sector",
    198: "Offline_Uncorrectable",
    199: "UDMA_CRC_Error_Count",
    177: "Wear_Leveling_Count",   # SSD
    231: "SSD_Life_Left",        # SSD
}
DANGER_THRESHOLDS = {
    "Reallocated_Sector_Ct": 1,
    "Reported_Uncorrect": 1,
    "Current_Pending_Sector": 1,
    "Offline_Uncorrectable": 1,
    "UDMA_CRC_Error_Count": 50,
}


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS readings (
        ts TEXT, device TEXT, attr_id INTEGER, attr_name TEXT, raw_value INTEGER
    )""")
    conn.commit()
    return conn


def list_devices_smartctl():
    out = subprocess.run(["smartctl", "--scan"], capture_output=True, text=True, creationflags=_NO_WINDOW)
    devices = []
    for line in out.stdout.splitlines():
        if line.strip():
            devices.append(line.split()[0])
    return devices


def read_smart_smartctl(device):
    r = subprocess.run(["smartctl", "-A", "-j", device], capture_output=True, text=True, creationflags=_NO_WINDOW)
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {}
    result = {}
    table = data.get("ata_smart_attributes", {}).get("table", [])
    for entry in table:
        aid = entry.get("id")
        if aid in WATCH_ATTRS:
            raw = entry.get("raw", {}).get("value")
            if raw is not None:
                result[WATCH_ATTRS[aid]] = raw
    overall = data.get("smart_status", {}).get("passed")
    return {"attrs": result, "overall_passed": overall}


def read_storage_reliability_counters():
    """Windows' built-in cross-vendor SMART-equivalent data (SATA + NVMe)
    via Get-StorageReliabilityCounter — needs Administrator, but requires no
    third-party install, unlike smartctl."""
    ps_cmd = (
        "Get-PhysicalDisk | ForEach-Object { "
        "$disk = $_; $rel = $_ | Get-StorageReliabilityCounter -ErrorAction Stop; "
        "[PSCustomObject]@{ "
        "FriendlyName = $disk.FriendlyName; "
        "Temperature = $rel.Temperature; "
        "Wear = $rel.Wear; "
        "ReadErrorsTotal = $rel.ReadErrorsTotal; "
        "WriteErrorsTotal = $rel.WriteErrorsTotal; "
        "PowerOnHours = $rel.PowerOnHours "
        "} } | ConvertTo-Json -Compress"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd],
                            capture_output=True, text=True, timeout=20, creationflags=_NO_WINDOW)
        out = r.stdout.strip()
        if not out or "Access to a CIM resource" in r.stderr or "requires elevation" in r.stderr:
            return []
        data = json.loads(out)
        if isinstance(data, dict):
            data = [data]
        return data
    except Exception:
        return []


def read_smart_wmi_fallback():
    """Older, coarser signal: MSStorageDriver_FailurePredictStatus (needs Admin)."""
    try:
        import wmi
        w = wmi.WMI(namespace="root\\wmi")
        results = []
        for item in w.MSStorageDriver_FailurePredictStatus():
            results.append({"device": item.InstanceName, "predict_failure": bool(item.PredictFailure)})
        return results
    except Exception:
        return []


def store_readings(conn, device, attrs):
    """attr_id is only meaningful for ATA SMART attribute names (WATCH_ATTRS);
    other sources (e.g. Get-StorageReliabilityCounter's Temperature/Wear) use
    -1 since they have no SMART ID, but the (device, attr_name) trend lookup
    doesn't depend on it."""
    ts = dt.datetime.utcnow().isoformat()
    for name, val in attrs.items():
        attr_id = next((k for k, v in WATCH_ATTRS.items() if v == name), -1)
        conn.execute("INSERT INTO readings VALUES (?, ?, ?, ?, ?)",
                     (ts, device, attr_id, name, val))
    conn.commit()


def trend_for(conn, device, attr_name):
    rows = conn.execute(
        "SELECT ts, raw_value FROM readings WHERE device=? AND attr_name=? ORDER BY ts",
        (device, attr_name)).fetchall()
    if len(rows) < 2:
        return None
    t0 = dt.datetime.fromisoformat(rows[0][0])
    xs = [(dt.datetime.fromisoformat(r[0]) - t0).total_seconds() / 86400 for r in rows]
    ys = [r[1] for r in rows]
    slope = np.polyfit(xs, ys, 1)[0]
    return {"slope_per_day": slope, "latest": ys[-1], "n_points": len(rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", help="Specific device, e.g. /dev/sda or \\\\.\\PhysicalDrive0")
    args = ap.parse_args()

    print("Disk Failure Early-Warning System\n" + "=" * 40)
    conn = init_db()
    has_smartctl = shutil.which("smartctl") is not None

    if has_smartctl:
        devices = [args.device] if args.device else list_devices_smartctl()
        if not devices:
            print("smartctl found but reported no devices. Try running as Administrator.")
        for device in devices:
            print(f"\nDevice: {device}")
            data = read_smart_smartctl(device)
            attrs = data.get("attrs", {})
            if not attrs:
                print("  No SMART attributes read (permissions? unsupported drive?).")
                continue
            print(f"  Overall SMART health: {'PASSED' if data.get('overall_passed') else 'FAILED / UNKNOWN'}")
            store_readings(conn, device, attrs)
            for name, val in attrs.items():
                danger = DANGER_THRESHOLDS.get(name)
                flag = "  <-- WARNING" if danger and val >= danger else ""
                print(f"  {name}: {val}{flag}")
                t = trend_for(conn, device, name)
                if t and t["n_points"] >= 3 and t["slope_per_day"] > 0:
                    print(f"    trend: rising ~{t['slope_per_day']:.3f}/day over {t['n_points']} samples")
    else:
        print("smartctl not found (install smartmontools: https://www.smartmontools.org/).")
        print("Trying Windows' built-in Get-StorageReliabilityCounter (needs Administrator)...")
        rel_counters = read_storage_reliability_counters()
        if rel_counters:
            for d in rel_counters:
                print(f"\nDevice: {d['FriendlyName']}")
                if d.get("Temperature") is not None:
                    print(f"  Temperature: {d['Temperature']}C")
                if d.get("Wear") is not None:
                    flag = "  <-- WARNING: high wear" if d["Wear"] and d["Wear"] > 80 else ""
                    print(f"  Wear: {d['Wear']}%{flag}")
                for field, label in [("ReadErrorsTotal", "Read errors"), ("WriteErrorsTotal", "Write errors")]:
                    if d.get(field):
                        flag = "  <-- WARNING" if d[field] > 0 else ""
                        print(f"  {label}: {d[field]}{flag}")
                if d.get("PowerOnHours") is not None:
                    print(f"  Power-on hours: {d['PowerOnHours']}")
                store_readings(conn, d["FriendlyName"],
                                {k: v for k, v in d.items() if k != "FriendlyName" and v is not None
                                 and k in {"Temperature", "Wear", "ReadErrorsTotal", "WriteErrorsTotal"}})
        else:
            print("Not available (run as Administrator for this data source, or install smartmontools).")
            print("Falling back to legacy WMI failure-prediction flags (coarser, ATA-era)...")
            results = read_smart_wmi_fallback()
            if not results:
                print("No failure-prediction data available either.")
            for r in results:
                flag = "  <-- PREDICTED FAILURE" if r["predict_failure"] else "  OK"
                print(f"  {r['device']}: {flag}")

    print("\nRun this tool periodically (e.g. weekly via Task Scheduler) to build a trend")
    print("and get earlier warning before thresholds are crossed.")


if __name__ == "__main__":
    main()
