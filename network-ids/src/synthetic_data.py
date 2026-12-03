"""
Synthetic flow-level network traffic generator.

IMPORTANT: This module does NOT use, download, or redistribute the real
CIC-IDS2017 dataset. Instead it PROCEDURALLY GENERATES flow records whose
column schema and class semantics are modeled on CIC-IDS2017 / CICFlowMeter,
so the same features and attack signatures described in that literature
(port scans, DoS floods, etc.) are reproduced statistically, from scratch.

Why synthetic data instead of the real dataset:
  - The full CIC-IDS2017 dataset is multiple GB and not obtainable inside
    this offline/sandboxed environment.
  - CIC-IDS2017 has a specific academic license/citation requirement,
    which we sidestep entirely by not redistributing it.
  - A synthetic generator lets us produce an arbitrarily large, perfectly
    labeled, reproducible dataset (fixed random seed) for a demo project.

The generator models three classes at the FLOW level:

  BENIGN    - normal client/server sessions (web browsing, DNS, SSH, etc.)
              with moderate, fairly symmetric packet exchange.

  PORTSCAN  - a scanning host probing many destination ports with very
              short flows (often a single SYN packet and, if the port is
              closed, a single RST reply), i.e. classic TCP SYN scan
              behaviour -- high flow rate, near-zero duration, high
              SYN/RST flag ratio, essentially no payload bytes.

  DOS       - a flood of packets in one direction at extremely high rate
              against a single victim port (SYN flood / ACK flood style),
              i.e. very high Flow Packets/s and Flow Bytes/s, heavily
              asymmetric fwd/bwd ratio, sustained over the flow duration.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.feature_schema import FEATURE_COLUMNS, LABEL_COLUMN


def _stats(arr: np.ndarray):
    """Return (max, min, mean, std) for a packet-length-like array, safe for len<=1."""
    if len(arr) == 0:
        return 0.0, 0.0, 0.0, 0.0
    return (
        float(np.max(arr)),
        float(np.min(arr)),
        float(np.mean(arr)),
        float(np.std(arr)) if len(arr) > 1 else 0.0,
    )


def _iat_stats(n_packets: int, rng: np.random.Generator, scale: float):
    """Simulate inter-arrival times for n_packets-1 gaps, return (total, mean, std, max, min)."""
    if n_packets <= 1:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    gaps = rng.exponential(scale=scale, size=n_packets - 1)
    return (
        float(np.sum(gaps)),
        float(np.mean(gaps)),
        float(np.std(gaps)) if len(gaps) > 1 else 0.0,
        float(np.max(gaps)),
        float(np.min(gaps)),
    )


COMMON_PORTS = [80, 443, 22, 53, 8080, 25, 110, 143, 3306, 5432]


def _gen_benign(rng: np.random.Generator) -> dict:
    n_fwd = int(rng.integers(2, 60))
    n_bwd = int(rng.integers(2, 60))

    fwd_lens = np.abs(rng.normal(loc=500, scale=250, size=n_fwd)).clip(40, 1500)
    bwd_lens = np.abs(rng.normal(loc=650, scale=300, size=n_bwd)).clip(40, 1500)

    fwd_max, fwd_min, fwd_mean, fwd_std = _stats(fwd_lens)
    bwd_max, bwd_min, bwd_mean, bwd_std = _stats(bwd_lens)

    duration = float(rng.lognormal(mean=0.5, sigma=1.2))  # seconds, wide spread
    duration = max(duration, 0.01)

    total_fwd_bytes = float(np.sum(fwd_lens))
    total_bwd_bytes = float(np.sum(bwd_lens))
    total_packets = n_fwd + n_bwd
    total_bytes = total_fwd_bytes + total_bwd_bytes

    flow_bytes_s = total_bytes / duration
    flow_packets_s = total_packets / duration

    f_tot, f_mean, f_std, f_max, f_min = _iat_stats(n_fwd, rng, scale=duration / max(n_fwd, 1))
    b_tot, b_mean, b_std, b_max, b_min = _iat_stats(n_bwd, rng, scale=duration / max(n_bwd, 1))
    flow_iat_mean = (f_mean + b_mean) / 2 if (n_fwd + n_bwd) > 2 else duration
    flow_iat_std = (f_std + b_std) / 2
    flow_iat_max = max(f_max, b_max)
    flow_iat_min = min(x for x in [f_min, b_min] if x > 0) if (f_min > 0 or b_min > 0) else 0.0

    psh_flags = int(rng.integers(0, max(n_fwd // 3, 1)))
    syn_flags = int(rng.integers(1, 3))
    ack_flags = int(rng.integers(max(n_fwd + n_bwd - 5, 1), n_fwd + n_bwd + 1))
    fin_flags = int(rng.integers(0, 2))
    rst_flags = int(rng.integers(0, 1))

    dst_port = int(rng.choice(COMMON_PORTS))

    return dict(
        **{
            "Destination Port": dst_port,
            "Flow Duration": duration,
            "Total Fwd Packets": n_fwd,
            "Total Backward Packets": n_bwd,
            "Total Length of Fwd Packets": total_fwd_bytes,
            "Total Length of Bwd Packets": total_bwd_bytes,
            "Fwd Packet Length Max": fwd_max,
            "Fwd Packet Length Min": fwd_min,
            "Fwd Packet Length Mean": fwd_mean,
            "Fwd Packet Length Std": fwd_std,
            "Bwd Packet Length Max": bwd_max,
            "Bwd Packet Length Min": bwd_min,
            "Bwd Packet Length Mean": bwd_mean,
            "Bwd Packet Length Std": bwd_std,
            "Flow Bytes/s": flow_bytes_s,
            "Flow Packets/s": flow_packets_s,
            "Flow IAT Mean": flow_iat_mean,
            "Flow IAT Std": flow_iat_std,
            "Flow IAT Max": flow_iat_max,
            "Flow IAT Min": flow_iat_min,
            "Fwd IAT Total": f_tot,
            "Fwd IAT Mean": f_mean,
            "Fwd IAT Std": f_std,
            "Fwd IAT Max": f_max,
            "Fwd IAT Min": f_min,
            "Bwd IAT Total": b_tot,
            "Bwd IAT Mean": b_mean,
            "Bwd IAT Std": b_std,
            "Bwd IAT Max": b_max,
            "Bwd IAT Min": b_min,
            "Fwd PSH Flags": psh_flags,
            "SYN Flag Count": syn_flags,
            "ACK Flag Count": ack_flags,
            "FIN Flag Count": fin_flags,
            "RST Flag Count": rst_flags,
            "Down/Up Ratio": (n_bwd / n_fwd) if n_fwd else 0.0,
            "Average Packet Size": total_bytes / max(total_packets, 1),
        }
    )


def _gen_portscan(rng: np.random.Generator) -> dict:
    # Very short flow: usually just a SYN, maybe a SYN+RST reply.
    n_fwd = int(rng.integers(1, 3))
    n_bwd = int(rng.integers(0, 2))

    fwd_lens = np.abs(rng.normal(loc=48, scale=8, size=n_fwd)).clip(40, 80)
    bwd_lens = np.abs(rng.normal(loc=48, scale=8, size=n_bwd)).clip(40, 80) if n_bwd else np.array([])

    fwd_max, fwd_min, fwd_mean, fwd_std = _stats(fwd_lens)
    bwd_max, bwd_min, bwd_mean, bwd_std = _stats(bwd_lens)

    duration = float(rng.uniform(0.00005, 0.03))  # near-instant probe

    total_fwd_bytes = float(np.sum(fwd_lens))
    total_bwd_bytes = float(np.sum(bwd_lens)) if n_bwd else 0.0
    total_packets = n_fwd + n_bwd
    total_bytes = total_fwd_bytes + total_bwd_bytes

    flow_bytes_s = total_bytes / duration
    flow_packets_s = total_packets / duration  # huge, since duration is tiny

    f_tot, f_mean, f_std, f_max, f_min = _iat_stats(n_fwd, rng, scale=duration / 2 + 1e-6)
    b_tot, b_mean, b_std, b_max, b_min = _iat_stats(n_bwd, rng, scale=duration / 2 + 1e-6)
    flow_iat_mean = duration
    flow_iat_std = 0.0
    flow_iat_max = duration
    flow_iat_min = duration

    psh_flags = 0
    syn_flags = int(rng.integers(1, 2) + n_fwd)  # scan packets are SYNs
    ack_flags = int(rng.integers(0, 1))
    fin_flags = 0
    rst_flags = int(rng.integers(0, 2))  # closed ports respond RST

    # Scanners hit a wide, effectively random spread of ports (including uncommon ones).
    dst_port = int(rng.integers(1, 65535))

    return dict(
        **{
            "Destination Port": dst_port,
            "Flow Duration": duration,
            "Total Fwd Packets": n_fwd,
            "Total Backward Packets": n_bwd,
            "Total Length of Fwd Packets": total_fwd_bytes,
            "Total Length of Bwd Packets": total_bwd_bytes,
            "Fwd Packet Length Max": fwd_max,
            "Fwd Packet Length Min": fwd_min,
            "Fwd Packet Length Mean": fwd_mean,
            "Fwd Packet Length Std": fwd_std,
            "Bwd Packet Length Max": bwd_max,
            "Bwd Packet Length Min": bwd_min,
            "Bwd Packet Length Mean": bwd_mean,
            "Bwd Packet Length Std": bwd_std,
            "Flow Bytes/s": flow_bytes_s,
            "Flow Packets/s": flow_packets_s,
            "Flow IAT Mean": flow_iat_mean,
            "Flow IAT Std": flow_iat_std,
            "Flow IAT Max": flow_iat_max,
            "Flow IAT Min": flow_iat_min,
            "Fwd IAT Total": f_tot,
            "Fwd IAT Mean": f_mean,
            "Fwd IAT Std": f_std,
            "Fwd IAT Max": f_max,
            "Fwd IAT Min": f_min,
            "Bwd IAT Total": b_tot,
            "Bwd IAT Mean": b_mean,
            "Bwd IAT Std": b_std,
            "Bwd IAT Max": b_max,
            "Bwd IAT Min": b_min,
            "Fwd PSH Flags": psh_flags,
            "SYN Flag Count": syn_flags,
            "ACK Flag Count": ack_flags,
            "FIN Flag Count": fin_flags,
            "RST Flag Count": rst_flags,
            "Down/Up Ratio": (n_bwd / n_fwd) if n_fwd else 0.0,
            "Average Packet Size": total_bytes / max(total_packets, 1),
        }
    )


def _gen_dos(rng: np.random.Generator) -> dict:
    # Sustained flood in the forward direction, tiny/no backward traffic.
    n_fwd = int(rng.integers(500, 20000))
    n_bwd = int(rng.integers(0, 5))

    fwd_lens = np.abs(rng.normal(loc=60, scale=20, size=n_fwd)).clip(40, 1500)
    bwd_lens = np.abs(rng.normal(loc=60, scale=20, size=n_bwd)).clip(40, 1500) if n_bwd else np.array([])

    fwd_max, fwd_min, fwd_mean, fwd_std = _stats(fwd_lens)
    bwd_max, bwd_min, bwd_mean, bwd_std = _stats(bwd_lens)

    duration = float(rng.uniform(0.5, 10.0))

    total_fwd_bytes = float(np.sum(fwd_lens))
    total_bwd_bytes = float(np.sum(bwd_lens)) if n_bwd else 0.0
    total_packets = n_fwd + n_bwd
    total_bytes = total_fwd_bytes + total_bwd_bytes

    flow_bytes_s = total_bytes / duration
    flow_packets_s = total_packets / duration  # extremely high

    f_tot, f_mean, f_std, f_max, f_min = _iat_stats(n_fwd, rng, scale=duration / max(n_fwd, 1))
    b_tot, b_mean, b_std, b_max, b_min = _iat_stats(n_bwd, rng, scale=duration / max(n_bwd, 1))
    flow_iat_mean = f_mean
    flow_iat_std = f_std
    flow_iat_max = f_max
    flow_iat_min = f_min

    psh_flags = 0
    syn_flags = int(n_fwd * rng.uniform(0.7, 1.0))  # SYN flood signature
    ack_flags = int(rng.integers(0, 5))
    fin_flags = 0
    rst_flags = int(rng.integers(0, 3))

    dst_port = int(rng.choice([80, 443, 53, 22]))  # single victim service

    return dict(
        **{
            "Destination Port": dst_port,
            "Flow Duration": duration,
            "Total Fwd Packets": n_fwd,
            "Total Backward Packets": n_bwd,
            "Total Length of Fwd Packets": total_fwd_bytes,
            "Total Length of Bwd Packets": total_bwd_bytes,
            "Fwd Packet Length Max": fwd_max,
            "Fwd Packet Length Min": fwd_min,
            "Fwd Packet Length Mean": fwd_mean,
            "Fwd Packet Length Std": fwd_std,
            "Bwd Packet Length Max": bwd_max,
            "Bwd Packet Length Min": bwd_min,
            "Bwd Packet Length Mean": bwd_mean,
            "Bwd Packet Length Std": bwd_std,
            "Flow Bytes/s": flow_bytes_s,
            "Flow Packets/s": flow_packets_s,
            "Flow IAT Mean": flow_iat_mean,
            "Flow IAT Std": flow_iat_std,
            "Flow IAT Max": flow_iat_max,
            "Flow IAT Min": flow_iat_min,
            "Fwd IAT Total": f_tot,
            "Fwd IAT Mean": f_mean,
            "Fwd IAT Std": f_std,
            "Fwd IAT Max": f_max,
            "Fwd IAT Min": f_min,
            "Bwd IAT Total": b_tot,
            "Bwd IAT Mean": b_mean,
            "Bwd IAT Std": b_std,
            "Bwd IAT Max": b_max,
            "Bwd IAT Min": b_min,
            "Fwd PSH Flags": psh_flags,
            "SYN Flag Count": syn_flags,
            "ACK Flag Count": ack_flags,
            "FIN Flag Count": fin_flags,
            "RST Flag Count": rst_flags,
            "Down/Up Ratio": (n_bwd / n_fwd) if n_fwd else 0.0,
            "Average Packet Size": total_bytes / max(total_packets, 1),
        }
    )


def generate_dataset(
    n_benign: int = 6000,
    n_portscan: int = 2000,
    n_dos: int = 2000,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate a labeled synthetic flow dataset with the CIC-IDS2017-style schema."""
    rng = np.random.default_rng(seed)

    rows = []
    labels = []
    for _ in range(n_benign):
        rows.append(_gen_benign(rng))
        labels.append("BENIGN")
    for _ in range(n_portscan):
        rows.append(_gen_portscan(rng))
        labels.append("PORTSCAN")
    for _ in range(n_dos):
        rows.append(_gen_dos(rng))
        labels.append("DOS")

    df = pd.DataFrame(rows, columns=FEATURE_COLUMNS)
    df[LABEL_COLUMN] = labels

    # Add measurement-style noise and a touch of label noise so the problem
    # isn't trivially separable (real captured traffic is never this clean).
    # Columns that must stay as clean integers (ports, packet/flag counts)
    # are excluded from the multiplicative noise.
    integer_cols = {
        "Destination Port",
        "Total Fwd Packets",
        "Total Backward Packets",
        "Fwd PSH Flags",
        "SYN Flag Count",
        "ACK Flag Count",
        "FIN Flag Count",
        "RST Flag Count",
    }
    noisy_cols = [c for c in FEATURE_COLUMNS if c not in integer_cols]
    noise = rng.normal(loc=1.0, scale=0.04, size=df[noisy_cols].shape)
    df[noisy_cols] = (df[noisy_cols].to_numpy() * noise).clip(min=0)

    flip_mask = rng.random(len(df)) < 0.01
    if flip_mask.any():
        alt_labels = rng.choice(["BENIGN", "PORTSCAN", "DOS"], size=flip_mask.sum())
        df.loc[flip_mask, LABEL_COLUMN] = alt_labels

    # Shuffle rows so classes aren't grouped together.
    df = df.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    return df


if __name__ == "__main__":
    df = generate_dataset()
    print(df[LABEL_COLUMN].value_counts())
    print(df.head())
