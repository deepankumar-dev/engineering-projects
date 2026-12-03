"""
Train a RandomForest classifier on the synthetic CIC-IDS2017-style flow
dataset (BENIGN / PORTSCAN / DOS) and save the model + evaluation report.

Usage:
    python train.py
    python train.py --dataset data/flows_dataset.csv   # reuse an existing CSV
    python train.py --n-benign 8000 --n-portscan 2500 --n-dos 2500
"""
import argparse
import json
import os
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.feature_schema import FEATURE_COLUMNS, LABEL_COLUMN, CLASSES
from src.synthetic_data import generate_dataset

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
MODELS_DIR = os.path.join(ROOT, "models")


def main():
    parser = argparse.ArgumentParser(description="Train the network-ids flow classifier")
    parser.add_argument("--dataset", default=None, help="Path to an existing flow CSV (skip generation)")
    parser.add_argument("--out-dataset", default=os.path.join(DATA_DIR, "flows_dataset.csv"))
    parser.add_argument("--n-benign", type=int, default=6000)
    parser.add_argument("--n-portscan", type=int, default=2000)
    parser.add_argument("--n-dos", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--test-size", type=float, default=0.25)
    parser.add_argument("--n-estimators", type=int, default=200)
    parser.add_argument("--model-out", default=os.path.join(MODELS_DIR, "ids_model.joblib"))
    args = parser.parse_args()

    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(MODELS_DIR, exist_ok=True)

    if args.dataset and os.path.exists(args.dataset):
        print(f"[train] Loading existing dataset: {args.dataset}")
        df = pd.read_csv(args.dataset)
    else:
        print(
            f"[train] Generating SYNTHETIC dataset "
            f"(benign={args.n_benign}, portscan={args.n_portscan}, dos={args.n_dos}, seed={args.seed})"
        )
        df = generate_dataset(
            n_benign=args.n_benign,
            n_portscan=args.n_portscan,
            n_dos=args.n_dos,
            seed=args.seed,
        )
        df.to_csv(args.out_dataset, index=False)
        print(f"[train] Saved dataset -> {args.out_dataset} ({len(df)} rows)")

    X = df[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan).fillna(0.0)
    y = df[LABEL_COLUMN]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=args.test_size, random_state=args.seed, stratify=y
    )

    print(f"[train] Train rows: {len(X_train)}  Test rows: {len(X_test)}")

    clf = RandomForestClassifier(
        n_estimators=args.n_estimators,
        max_depth=None,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=args.seed,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)

    labels_sorted = sorted(y.unique())
    report_txt = classification_report(y_test, y_pred, labels=labels_sorted, digits=4)
    print("\n[train] Classification report (held-out test set):")
    print(report_txt)

    cm = confusion_matrix(y_test, y_pred, labels=labels_sorted)
    print("[train] Confusion matrix (rows=true, cols=pred):")
    print("Labels:", labels_sorted)
    print(cm)

    precision, recall, f1, support = precision_recall_fscore_support(
        y_test, y_pred, labels=labels_sorted, zero_division=0
    )
    metrics = {
        "labels": labels_sorted,
        "precision": precision.tolist(),
        "recall": recall.tolist(),
        "f1": f1.tolist(),
        "support": support.tolist(),
        "confusion_matrix": cm.tolist(),
        "n_train": len(X_train),
        "n_test": len(X_test),
    }

    # Feature importances (useful for the README / talking points in interviews).
    importances = sorted(
        zip(FEATURE_COLUMNS, clf.feature_importances_), key=lambda t: t[1], reverse=True
    )
    print("\n[train] Top 10 most important features:")
    for name, imp in importances[:10]:
        print(f"  {name:35s} {imp:.4f}")

    bundle = {
        "model": clf,
        "feature_columns": FEATURE_COLUMNS,
        "classes": list(clf.classes_),
    }
    joblib.dump(bundle, args.model_out)
    print(f"\n[train] Saved trained model -> {args.model_out}")

    metrics_path = os.path.join(MODELS_DIR, "metrics.json")
    with open(metrics_path, "w") as f:
        json.dump(metrics, f, indent=2)
    print(f"[train] Saved metrics -> {metrics_path}")


if __name__ == "__main__":
    main()
