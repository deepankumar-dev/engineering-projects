# network-ids

A machine-learning based **Network Intrusion Detection System (NIDS)** that
classifies network *flows* (not individual packets) as `BENIGN`,
`PORTSCAN`, or `DOS`, using the same kind of flow-level statistical
features popularized by the CIC-IDS2017 dataset / CICFlowMeter tool
(duration, packet counts, byte rates, packet-length statistics, TCP flag
counts, inter-arrival times, etc.).

It ships with:

- A **synthetic flow-data generator** (`src/synthetic_data.py`) that mimics
  the CIC-IDS2017 feature schema and known attack signatures.
- `train.py` — trains a `RandomForestClassifier` and reports precision /
  recall / F1 / confusion matrix on a held-out test split.
- `live_detect.py` — scores flows in (near-)real time. It **auto-detects**
  whether raw packet capture is actually possible in the current
  environment: if scapy/Npcap access is available it sniffs real local
  traffic and aggregates it into flows; if not, it transparently falls back
  to **replay mode**, streaming pre-built flow records from a CSV through
  the exact same scoring pipeline.
- `src/flow_features.py` — a `FlowTracker` that aggregates raw scapy
  packets into flow-level feature rows matching the training schema, using
  a sliding idle-timeout window (this is the code path used in true live
  capture mode).

---

## Why synthetic data (not the real CIC-IDS2017 dataset)

The original CIC-IDS2017 dataset is several **gigabytes**, distributed
under an academic citation/usage license, and was not obtainable inside
this offline/sandboxed build environment. Rather than skip the "real
dataset" step entirely, this project **procedurally generates** a labeled
flow dataset that:

- Uses the **same column schema** as CIC-IDS2017's flow features (`Flow
  Duration`, `Total Fwd Packets`, `Flow Bytes/s`, `SYN Flag Count`, etc. —
  see `src/feature_schema.py`).
- Reproduces the **statistical signatures** of the same attack families
  CIC-IDS2017 documents:
  - **PortScan-like**: many extremely short flows (a handful of packets,
    sub-30ms duration), each hitting a different, effectively random
    destination port, dominated by SYN (and sometimes RST) flags with
    near-zero payload — classic TCP SYN-scan behaviour.
  - **DoS-like**: a large, one-directional flood of small packets
    (SYN-flood style) against a single victim port, producing extreme
    `Flow Packets/s` / `Flow Bytes/s` and a heavily asymmetric
    forward/backward packet ratio.
  - **BENIGN**: moderate, fairly symmetric client/server exchanges
    (web/DNS/SSH/mail/DB-style ports) with normal packet-size and
    inter-arrival-time distributions.
- Adds measurement-style Gaussian noise (±4%) to numeric features and ~1%
  random label noise so the classification problem isn't trivially
  separable — real captured traffic never looks statistically perfect.
- Uses a **fixed random seed**, so `python train.py` reproduces the exact
  same dataset and results on any machine — no download required.

**This is explicitly not the real CIC-IDS2017 dataset.** It is a
from-scratch generator built to demonstrate the same feature engineering
and modeling technique without the large-download/licensing problem. This
is documented here and again at the top of `src/synthetic_data.py`.

---

## Feature schema (CIC-IDS2017-inspired)

All 37 features live in `src/feature_schema.py::FEATURE_COLUMNS`. Highlights:

| Category | Example features |
|---|---|
| Volume | `Total Fwd Packets`, `Total Backward Packets`, `Total Length of Fwd/Bwd Packets` |
| Rate | `Flow Bytes/s`, `Flow Packets/s`, `Flow Duration` |
| Packet-size stats | `Fwd/Bwd Packet Length Max/Min/Mean/Std`, `Average Packet Size` |
| Timing | `Flow/Fwd/Bwd IAT Mean/Std/Max/Min/Total` (inter-arrival times) |
| TCP flags | `SYN/ACK/FIN/RST Flag Count`, `Fwd PSH Flags` |
| Shape | `Down/Up Ratio`, `Destination Port` |

Both the synthetic-data generator (training) and the live/replay flow
aggregator (`src/flow_features.py`) produce rows with **exactly this
schema**, so the same trained model scores both.

---

## Setup

```bash
cd network-ids
python -m venv .venv        # optional but recommended
.venv\Scripts\activate       # Windows
pip install -r requirements.txt
```

Dependencies: `scikit-learn`, `pandas`, `numpy`, `scapy`, `joblib` (`matplotlib` optional, unused by the CLI scripts).

## Train the model

```bash
python train.py
```

This generates the synthetic dataset (10,000 flows: 6,000 BENIGN / 2,000
PORTSCAN / 2,000 DOS) into `data/flows_dataset.csv`, trains a
`RandomForestClassifier` (200 trees, class-balanced) on a 75/25
train/test split, prints a classification report + confusion matrix, and
saves the model to `models/ids_model.joblib` plus metrics to
`models/metrics.json`.

### Actual held-out test-set results (this run)

```
              precision    recall  f1-score   support

      BENIGN     0.9947    0.9967    0.9957      1495
         DOS     0.9940    0.9940    0.9940       500
    PORTSCAN     0.9900    0.9842    0.9871       505

    accuracy                         0.9936      2500
   macro avg     0.9929    0.9916    0.9922      2500
weighted avg     0.9936    0.9936    0.9936      2500

Confusion matrix (rows=true, cols=pred), labels: ['BENIGN', 'DOS', 'PORTSCAN']
[[1490    2    3]
 [   1  497    2]
 [   7    1  497]]
```

Top predictive features by RandomForest importance: `Fwd Packet Length Max`,
`Total Fwd Packets`, `Total Length of Fwd Packets`, `SYN Flag Count`,
`Bwd Packet Length Mean` — consistent with the attack signatures the
generator encodes (SYN-heavy tiny flows for scans, huge one-directional
packet counts for DoS).

## Run the detection demo

```bash
python live_detect.py
```

`live_detect.py --mode auto` (the default) first **checks whether live
packet capture actually works** in the current environment by attempting a
short scapy `sniff()` call, then picks a mode automatically:

- If it works → **live mode**: sniffs real local traffic for `--duration`
  seconds (default 20s), aggregates packets into flows with a 5s idle
  timeout via `src/flow_features.py`, and scores each completed flow.
- If it does not work → **replay mode**: streams the held-out flow records
  in `data/sample_flows.csv` through the identical scoring function used
  by live mode, printing the same alert format.

You can also force a mode explicitly:

```bash
python live_detect.py --mode replay --replay data/sample_flows.csv
python live_detect.py --mode live --iface "Ethernet" --duration 30
```

### Which mode actually ran in this environment

**Replay mode.** This build/test environment is a non-Administrator
Windows shell with no Npcap/WinPcap driver installed. Attempting live
capture fails immediately with:

```
RuntimeError: Sniffing and sending packets is not available at layer 2:
winpcap is not installed. You may use conf.L3socket or conf.L3socket6
to access layer 3.
```

`live_detect.py` detects this automatically (see `_scapy_capture_available()`)
and falls back to replay mode without crashing. The **live-capture code
path is fully implemented and documented** in `src/flow_features.py` /
`live_detect.py::run_live()` — on a machine with Npcap installed and the
script run **as Administrator** (Windows) or with `sudo`/`CAP_NET_RAW`
(Linux), `--mode live` will sniff real traffic instead.

`data/sample_flows.csv` is a **held-out** set of 60 synthetic flow
records (generated with a different random seed than training, via
`scripts/make_sample_flows.py`) arranged like a real capture session:
15 benign flows, then a 15-flow port-scan burst, more benign flows, a
5-flow DoS burst, then benign flows again.

### Actual replay-mode output (this run)

```
[live_detect] REPLAY MODE — feeding pre-captured/synthetic flow records from: data/sample_flows.csv
[flow 00000] OK      dst_port=110    pps=      67.5 pred=BENIGN   conf=1.00 (truth=BENIGN)
...
[flow 00014] OK      dst_port=53     pps=      44.6 pred=BENIGN   conf=0.98 (truth=BENIGN)
[flow 00015] !! ALERT !!  dst_port=42979  dur=0.02146s pps=        46.0 pred=PORTSCAN conf=1.00 (truth=PORTSCAN)
[flow 00016] !! ALERT !!  dst_port=26689  dur=0.01331s pps=       161.2 pred=PORTSCAN conf=1.00 (truth=PORTSCAN)
[flow 00017] !! ALERT !!  dst_port=31875  dur=0.00160s pps=      1266.6 pred=PORTSCAN conf=1.00 (truth=PORTSCAN)
...(15 consecutive PORTSCAN flows, all correctly flagged)...
[flow 00029] !! ALERT !!  dst_port=1466   dur=0.00688s pps=       283.2 pred=PORTSCAN conf=1.00 (truth=PORTSCAN)
[flow 00030] OK      dst_port=53     pps=      19.0 pred=BENIGN   conf=0.94 (truth=BENIGN)
...
[flow 00044] OK      dst_port=53     pps=       1.1 pred=BENIGN   conf=0.99 (truth=BENIGN)
[flow 00045] !! ALERT !!  dst_port=80     dur=10.10790s pps=       226.1 pred=DOS      conf=0.99 (truth=DOS)
[flow 00046] !! ALERT !!  dst_port=80     dur=1.25872s pps=      8082.9 pred=DOS      conf=1.00 (truth=DOS)
[flow 00047] !! ALERT !!  dst_port=53     dur=3.55549s pps=      1198.9 pred=DOS      conf=1.00 (truth=DOS)
[flow 00048] !! ALERT !!  dst_port=22     dur=4.82355s pps=      2651.0 pred=DOS      conf=1.00 (truth=DOS)
[flow 00049] !! ALERT !!  dst_port=80     dur=7.03679s pps=      1055.8 pred=DOS      conf=1.00 (truth=DOS)
[flow 00050] OK      dst_port=443    pps=      64.2 pred=BENIGN   conf=1.00 (truth=BENIGN)
...
[flow 00059] OK      dst_port=22     pps=     246.4 pred=BENIGN   conf=1.00 (truth=BENIGN)

[live_detect] Replay finished: 60 flows scored, 20 alerts raised.

[live_detect] Ground-truth evaluation for this replay run:
              precision    recall  f1-score   support

      BENIGN     1.0000    1.0000    1.0000        40
         DOS     1.0000    1.0000    1.0000         5
    PORTSCAN     1.0000    1.0000    1.0000        15

    accuracy                         1.0000        60
   macro avg     1.0000    1.0000    1.0000        60
weighted avg     1.0000    1.0000    1.0000        60

Confusion matrix (rows=true, cols=pred), labels: ['BENIGN', 'DOS', 'PORTSCAN']
[[40  0  0]
 [ 0  5  0]
 [ 0  0 15]]
```

Every PORTSCAN and DOS flow in this held-out replay batch was correctly
flagged (20/20 alerts, 0 false positives, 0 false negatives) — note the
port-scan flows are caught by their sub-30ms duration + huge implied
packet rate + random high destination ports, and the DoS flows are caught
by their extreme `Flow Packets/s` (hundreds to thousands of packets/sec)
sustained over multi-second durations, exactly the signatures the
generator (and real attacks) produce.

---

## Project layout

```
network-ids/
├── README.md
├── requirements.txt
├── train.py                    # generate/load data, train, evaluate, save model
├── live_detect.py              # live sniff (auto-detected) or CSV replay scoring
├── src/
│   ├── feature_schema.py       # the 37-column CIC-IDS2017-style feature list
│   ├── synthetic_data.py       # synthetic BENIGN/PORTSCAN/DOS flow generator
│   └── flow_features.py        # packet -> flow aggregation for live capture
├── scripts/
│   └── make_sample_flows.py    # builds the held-out data/sample_flows.csv
├── data/
│   └── sample_flows.csv        # held-out flows used by the replay demo
└── models/
    ├── ids_model.joblib        # trained RandomForest + feature list + classes
    └── metrics.json            # last training run's metrics
```

## Limitations / honesty notes

- The dataset is **synthetic**, not real captured traffic — it demonstrates
  the ML + feature-engineering pipeline, not real-world generalization.
  A production NIDS would need to be trained/validated on real, diverse
  network captures (and continuously retrained as traffic patterns drift).
- The live-capture feature aggregator (`src/flow_features.py`) is a
  simplified, best-effort reimplementation of what CICFlowMeter computes,
  not a byte-for-byte port of it.
- Live capture was **not actually exercised end-to-end** in this
  environment because raw-socket access isn't available (no Npcap, no
  Administrator shell). The code path is implemented and would need to be
  verified on a machine with those privileges.
- This is a defensive/educational project: it detects and reports
  suspicious flow patterns, it does not block, quarantine, or actively
  respond to traffic.
