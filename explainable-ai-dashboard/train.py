"""
Trains a RandomForestClassifier on the synthetic loan-approval dataset and
saves the trained model, the train/test split, and evaluation metrics to
disk so the Streamlit dashboard (app.py) can load them without retraining.

This script is intentionally generic about column names: it reads
CATEGORICAL_COLS / TARGET_COL from config below. To swap in a different CSV,
edit those constants (and optionally DATA_PATH) and rerun.

Run:
    python train.py
Produces:
    model/model.joblib          - trained sklearn pipeline
    model/metrics.json          - accuracy / ROC-AUC / classification report
    model/train_test_split.joblib - X_train, X_test, y_train, y_test (for the dashboard)
"""

import json
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, roc_auc_score
from sklearn.model_selection import train_test_split

# ---- Config: change these to point at a different dataset ----
DATA_PATH = "data/loan_approval.csv"
TARGET_COL = "loan_approved"
CATEGORICAL_COLS = ["home_ownership", "employment_type"]  # already integer-encoded
MODEL_DIR = "model"
RANDOM_STATE = 42


def main():
    os.makedirs(MODEL_DIR, exist_ok=True)

    if not os.path.exists(DATA_PATH):
        raise FileNotFoundError(
            f"{DATA_PATH} not found. Run `python make_dataset.py` first."
        )

    df = pd.read_csv(DATA_PATH)
    feature_cols = [c for c in df.columns if c != TARGET_COL]

    X = df[feature_cols]
    y = df[TARGET_COL]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE, stratify=y
    )

    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=8,
        min_samples_leaf=5,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    y_proba = model.predict_proba(X_test)[:, 1]

    accuracy = accuracy_score(y_test, y_pred)
    auc = roc_auc_score(y_test, y_proba)
    report = classification_report(y_test, y_pred, output_dict=True)

    metrics = {
        "accuracy": accuracy,
        "roc_auc": auc,
        "classification_report": report,
        "n_train": len(X_train),
        "n_test": len(X_test),
        "feature_cols": feature_cols,
        "categorical_cols": CATEGORICAL_COLS,
        "target_col": TARGET_COL,
    }

    joblib.dump(model, os.path.join(MODEL_DIR, "model.joblib"))
    joblib.dump(
        {"X_train": X_train, "X_test": X_test, "y_train": y_train, "y_test": y_test},
        os.path.join(MODEL_DIR, "train_test_split.joblib"),
    )
    with open(os.path.join(MODEL_DIR, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)

    print("Training complete.")
    print(f"Accuracy: {accuracy:.4f}")
    print(f"ROC-AUC:  {auc:.4f}")
    print(f"Model saved to {MODEL_DIR}/model.joblib")


if __name__ == "__main__":
    main()
