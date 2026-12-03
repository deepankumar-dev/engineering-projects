"""
Build data/sample_flows.csv: a small, held-out (different random seed than
training), shuffled set of flow records used by live_detect.py's replay demo.
Includes a mix of BENIGN traffic, a PORTSCAN burst, and a DOS burst, ordered
loosely like a real capture session (benign background, then an attack).
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.synthetic_data import generate_dataset
from src.feature_schema import FEATURE_COLUMNS, LABEL_COLUMN

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "sample_flows.csv")


def main():
    # Different seed than train.py's default (42) => genuinely held-out flows.
    df = generate_dataset(n_benign=40, n_portscan=15, n_dos=5, seed=1337)

    # Arrange into a narrative: benign background traffic, then a port-scan
    # burst, then a DoS burst, then more benign traffic -- like a real
    # session log rather than fully shuffled rows.
    benign = df[df[LABEL_COLUMN] == "BENIGN"].reset_index(drop=True)
    portscan = df[df[LABEL_COLUMN] == "PORTSCAN"].reset_index(drop=True)
    dos = df[df[LABEL_COLUMN] == "DOS"].reset_index(drop=True)

    ordered = pd.concat(
        [
            benign.iloc[:15],
            portscan,
            benign.iloc[15:30],
            dos,
            benign.iloc[30:],
        ],
        ignore_index=True,
    )

    ordered.to_csv(OUT, index=False)
    print(f"Saved {len(ordered)} flow records -> {OUT}")
    print(ordered[LABEL_COLUMN].value_counts())


if __name__ == "__main__":
    main()
