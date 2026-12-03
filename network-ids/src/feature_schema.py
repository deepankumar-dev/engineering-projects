"""
Flow-level feature schema used throughout this project.

The column names and semantics intentionally mirror the well-known
CIC-IDS2017 flow-feature dataset (as produced by the CICFlowMeter tool),
so that anyone familiar with that dataset recognizes the schema
immediately. The values in this project are NOT taken from CIC-IDS2017 --
see data/README.md and the top-level README for details on the synthetic
data generation used instead.

Every flow record (one row) summarizes a single bidirectional network
"flow", identified by (src_ip, src_port, dst_ip, dst_port, protocol),
over its lifetime.
"""

# Ordered list of numeric feature columns fed to the ML model.
# (Non-feature bookkeeping columns such as Label / flow id are kept separate.)
FEATURE_COLUMNS = [
    "Destination Port",
    "Flow Duration",
    "Total Fwd Packets",
    "Total Backward Packets",
    "Total Length of Fwd Packets",
    "Total Length of Bwd Packets",
    "Fwd Packet Length Max",
    "Fwd Packet Length Min",
    "Fwd Packet Length Mean",
    "Fwd Packet Length Std",
    "Bwd Packet Length Max",
    "Bwd Packet Length Min",
    "Bwd Packet Length Mean",
    "Bwd Packet Length Std",
    "Flow Bytes/s",
    "Flow Packets/s",
    "Flow IAT Mean",
    "Flow IAT Std",
    "Flow IAT Max",
    "Flow IAT Min",
    "Fwd IAT Total",
    "Fwd IAT Mean",
    "Fwd IAT Std",
    "Fwd IAT Max",
    "Fwd IAT Min",
    "Bwd IAT Total",
    "Bwd IAT Mean",
    "Bwd IAT Std",
    "Bwd IAT Max",
    "Bwd IAT Min",
    "Fwd PSH Flags",
    "SYN Flag Count",
    "ACK Flag Count",
    "FIN Flag Count",
    "RST Flag Count",
    "Down/Up Ratio",
    "Average Packet Size",
]

LABEL_COLUMN = "Label"

# Class names used across training / detection.
CLASSES = ["BENIGN", "PORTSCAN", "DOS"]

ALL_COLUMNS = FEATURE_COLUMNS + [LABEL_COLUMN]
