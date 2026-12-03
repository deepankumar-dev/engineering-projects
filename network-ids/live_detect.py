"""
Live (or replayed) network intrusion detection.

Two modes:

  live    - Uses scapy to sniff real packets on a local network interface,
            aggregates them into flow-level features with src/flow_features.py
            over a sliding time window, and scores each completed flow with
            the trained model. REQUIRES raw-socket / npcap access, which on
            Windows means Administrator + Npcap installed, and on Linux
            means root or CAP_NET_RAW. This script auto-detects whether
            that access is available.

  replay  - Reads pre-built flow records from a CSV (matching the training
            feature schema) and feeds them through the *same* scoring
            pipeline at a configurable pace, printing alerts exactly like
            live mode would. This is the mode documented as the working
            demo in README.md, because this sandboxed environment does not
            have the Administrator / raw-socket privileges live capture
            needs.

Usage:
    python live_detect.py                      # auto: try live, else replay sample data
    python live_detect.py --mode replay --replay data/sample_flows.csv
    python live_detect.py --mode live --duration 30 --iface "Ethernet"
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.feature_schema import FEATURE_COLUMNS, LABEL_COLUMN

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_MODEL = os.path.join(ROOT, "models", "ids_model.joblib")
DEFAULT_REPLAY_CSV = os.path.join(ROOT, "data", "sample_flows.csv")


def load_model(path):
    if not os.path.exists(path):
        print(f"[live_detect] ERROR: model not found at {path}. Run `python train.py` first.")
        sys.exit(1)
    bundle = joblib.load(path)
    return bundle["model"], bundle["feature_columns"]


def score_row(model, feature_columns, row: dict):
    X = pd.DataFrame([{c: row.get(c, 0.0) for c in feature_columns}])
    X = X.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    pred = model.predict(X)[0]
    proba = model.predict_proba(X)[0]
    classes = list(model.classes_)
    conf = float(proba[classes.index(pred)])
    return pred, conf


def print_alert(i, row, pred, conf, truth=None):
    dport = row.get("Destination Port", "?")
    dur = row.get("Flow Duration", 0.0)
    pps = row.get("Flow Packets/s", 0.0)
    tag = f"[flow {i:05d}]"
    truth_str = f" (truth={truth})" if truth is not None else ""
    if pred == "BENIGN":
        print(f"{tag} OK      dst_port={dport:<6} pps={pps:>10.1f} pred={pred:<8} conf={conf:.2f}{truth_str}")
    else:
        print(
            f"{tag} !! ALERT !!  dst_port={dport:<6} dur={dur:.5f}s pps={pps:>12.1f} "
            f"pred={pred:<8} conf={conf:.2f}{truth_str}"
        )


def run_replay(model, feature_columns, csv_path, delay):
    print(f"[live_detect] REPLAY MODE — feeding pre-captured/synthetic flow records from: {csv_path}")
    df = pd.read_csv(csv_path)
    truths = df[LABEL_COLUMN].tolist() if LABEL_COLUMN in df.columns else None
    preds = []
    n_alerts = 0

    for i, (_, row) in enumerate(df.iterrows()):
        row_dict = row.to_dict()
        pred, conf = score_row(model, feature_columns, row_dict)
        preds.append(pred)
        if pred != "BENIGN":
            n_alerts += 1
        truth = truths[i] if truths else None
        print_alert(i, row_dict, pred, conf, truth)
        if delay > 0:
            time.sleep(delay)

    print(f"\n[live_detect] Replay finished: {len(df)} flows scored, {n_alerts} alerts raised.")

    if truths:
        from sklearn.metrics import classification_report, confusion_matrix

        labels_sorted = sorted(set(truths))
        print("\n[live_detect] Ground-truth evaluation for this replay run:")
        print(classification_report(truths, preds, labels=labels_sorted, digits=4))
        print("Confusion matrix (rows=true, cols=pred), labels:", labels_sorted)
        print(confusion_matrix(truths, preds, labels=labels_sorted))


def _scapy_capture_available(iface=None):
    """Best-effort check: can we actually open a raw socket / npcap handle here?"""
    try:
        from scapy.all import sniff
    except ImportError as e:
        return False, f"scapy not importable: {e}"
    try:
        # A 1-packet, short-timeout sniff will raise immediately on Windows
        # without Npcap/admin, or on Linux without root/CAP_NET_RAW.
        sniff(count=1, timeout=2, iface=iface, store=False)
        return True, "ok"
    except PermissionError as e:
        return False, f"PermissionError: {e}"
    except OSError as e:
        return False, f"OSError: {e}"
    except Exception as e:  # scapy raises various Scapy_Exception subtypes
        return False, f"{type(e).__name__}: {e}"


def run_live(model, feature_columns, iface, duration):
    from scapy.all import sniff
    from src.flow_features import FlowTracker

    tracker = FlowTracker()
    n_alerts = 0
    n_flows = 0
    start = time.time()

    def handle(pkt):
        nonlocal n_alerts, n_flows
        finished = tracker.process_packet(pkt)
        if finished:
            n_flows += 1
            pred, conf = score_row(model, feature_columns, finished)
            if pred != "BENIGN":
                n_alerts += 1
            print_alert(n_flows, finished, pred, conf)
        # Also sweep any flows that have simply gone idle (no new packet arrived).
        for row in tracker.sweep_idle():
            n_flows += 1
            pred, conf = score_row(model, feature_columns, row)
            if pred != "BENIGN":
                n_alerts += 1
            print_alert(n_flows, row, pred, conf)

    print(f"[live_detect] LIVE CAPTURE MODE — sniffing on iface={iface or '(default)'} for {duration}s ...")
    sniff(iface=iface, prn=handle, timeout=duration, store=False)

    for row in tracker.flush_all():
        n_flows += 1
        pred, conf = score_row(model, feature_columns, row)
        if pred != "BENIGN":
            n_alerts += 1
        print_alert(n_flows, row, pred, conf)

    elapsed = time.time() - start
    print(f"\n[live_detect] Live capture finished after {elapsed:.1f}s: {n_flows} flows scored, {n_alerts} alerts.")


def main():
    parser = argparse.ArgumentParser(description="network-ids live / replay detection demo")
    parser.add_argument("--mode", choices=["auto", "live", "replay"], default="auto")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--replay", default=DEFAULT_REPLAY_CSV, help="CSV of flow records for replay mode")
    parser.add_argument("--delay", type=float, default=0.0, help="Seconds to sleep between replayed flows")
    parser.add_argument("--iface", default=None, help="Network interface for live capture")
    parser.add_argument("--duration", type=float, default=20.0, help="Seconds to sniff in live mode")
    args = parser.parse_args()

    model, feature_columns = load_model(args.model)

    if args.mode == "replay":
        run_replay(model, feature_columns, args.replay, args.delay)
        return

    if args.mode == "live":
        ok, reason = _scapy_capture_available(args.iface)
        if not ok:
            print(f"[live_detect] ERROR: live capture unavailable ({reason}).")
            print("[live_detect] On Windows this requires Npcap + running as Administrator.")
            print("[live_detect] Re-run with --mode replay to use the CSV-replay demo instead.")
            sys.exit(1)
        run_live(model, feature_columns, args.iface, args.duration)
        return

    # auto
    print("[live_detect] Checking whether live packet capture is available in this environment...")
    ok, reason = _scapy_capture_available(args.iface)
    if ok:
        print("[live_detect] Live capture available -- starting live sniff.")
        run_live(model, feature_columns, args.iface, args.duration)
    else:
        print(f"[live_detect] Live capture NOT available here ({reason}).")
        print("[live_detect] Falling back to REPLAY MODE using pre-built flow CSV.")
        run_replay(model, feature_columns, args.replay, args.delay)


if __name__ == "__main__":
    main()
