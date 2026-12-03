"""
train.py
--------
Trains and evaluates fraud-detection models on the synthetic transaction
dataset, with a strong focus on correctly handling severe class imbalance.

Pipeline:
1. Load (or generate) the synthetic transaction data.
2. Stratified train/test split (stratification is important so the tiny
   fraud class is represented proportionally in both splits).
3. Preprocess: one-hot encode merchant_category, scale numeric features.
4. Handle imbalance on the TRAINING SET ONLY:
     - SMOTE (oversampling the minority class) for the RandomForest model.
     - class_weight="balanced" for Logistic Regression (a second, cheaper
       way of telling the model to pay more attention to the rare class).
   Both techniques are shown so the README/report can compare them.
5. Train: Logistic Regression baseline + RandomForest.
6. Evaluate on the untouched, still-imbalanced test set using metrics that
   remain meaningful under imbalance: precision, recall, F1, PR-AUC (average
   precision), ROC-AUC, and a confusion matrix.
7. Explicitly compute a "predict everything as not-fraud" baseline to show
   why raw accuracy is a misleading metric here.
8. Save the best model (by PR-AUC) to models/fraud_model.joblib along with
   the preprocessing pipeline, feature names, and chosen decision threshold.
"""

import json
import os
import time

import joblib
import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from generate_data import generate_transactions

RANDOM_SEED = 42
DATA_PATH = "data/transactions.csv"
MODEL_PATH = "models/fraud_model.joblib"
REPORT_PATH = "reports/metrics_report.json"

NUMERIC_FEATURES = [
    "amount", "hour_of_day", "distance_from_home_km",
    "distance_from_last_txn_km", "is_foreign_transaction", "is_online",
    "card_present", "txns_last_24h", "account_age_days", "cardholder_age",
    "amount_to_avg_ratio",
]
CATEGORICAL_FEATURES = ["merchant_category"]
TARGET = "is_fraud"


def load_or_generate_data() -> pd.DataFrame:
    if os.path.exists(DATA_PATH):
        print(f"Loading existing dataset from {DATA_PATH}")
        return pd.read_csv(DATA_PATH)
    print("No existing dataset found, generating a new synthetic dataset...")
    os.makedirs("data", exist_ok=True)
    df = generate_transactions()
    df.to_csv(DATA_PATH, index=False)
    return df


def build_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ]
    )


def evaluate_model(name, y_true, y_pred, y_proba):
    precision = precision_score(y_true, y_pred, zero_division=0)
    recall = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    pr_auc = average_precision_score(y_true, y_proba)
    roc_auc = roc_auc_score(y_true, y_proba)
    cm = confusion_matrix(y_true, y_pred)
    accuracy = (y_pred == y_true).mean()

    print(f"\n=== {name} ===")
    print(f"Accuracy : {accuracy:.4f}  (misleading here, see naive baseline below)")
    print(f"Precision: {precision:.4f}")
    print(f"Recall   : {recall:.4f}")
    print(f"F1       : {f1:.4f}")
    print(f"PR-AUC   : {pr_auc:.4f}  (average precision; the key metric for rare-event detection)")
    print(f"ROC-AUC  : {roc_auc:.4f}")
    print(f"Confusion matrix [[TN FP] [FN TP]]:\n{cm}")

    return {
        "name": name,
        "accuracy": float(accuracy),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "pr_auc": float(pr_auc),
        "roc_auc": float(roc_auc),
        "confusion_matrix": cm.tolist(),
    }


def naive_baseline_report(y_test):
    """Show why accuracy alone is misleading on imbalanced data: a model
    that predicts "not fraud" for every single transaction."""
    y_pred_naive = np.zeros_like(y_test)
    accuracy = (y_pred_naive == y_test).mean()
    recall = recall_score(y_test, y_pred_naive, zero_division=0)
    precision = precision_score(y_test, y_pred_naive, zero_division=0)
    print("\n=== Naive baseline: 'always predict NOT FRAUD' ===")
    print(f"Accuracy : {accuracy:.4f}  <-- looks great, but...")
    print(f"Recall   : {recall:.4f}  <-- catches ZERO fraud, useless in practice")
    print(f"Precision: {precision:.4f}")
    return {
        "name": "naive_always_not_fraud",
        "accuracy": float(accuracy),
        "precision": float(precision),
        "recall": float(recall),
        "f1": 0.0,
        "pr_auc": None,
        "roc_auc": None,
        "confusion_matrix": confusion_matrix(y_test, y_pred_naive).tolist(),
    }


def pick_threshold_for_target_precision(y_true, y_proba, min_precision=0.5):
    """Pick a probability threshold that gives the best recall subject to a
    minimum precision constraint. Falls back to 0.5 if unattainable."""
    precisions, recalls, thresholds = precision_recall_curve(y_true, y_proba)
    best_threshold = 0.5
    best_recall = -1
    for p, r, t in zip(precisions[:-1], recalls[:-1], thresholds):
        if p >= min_precision and r > best_recall:
            best_recall = r
            best_threshold = t
    return float(best_threshold)


def main():
    t0 = time.time()
    os.makedirs("models", exist_ok=True)
    os.makedirs("reports", exist_ok=True)

    df = load_or_generate_data()
    print(f"Dataset shape: {df.shape}, fraud rate: {df[TARGET].mean():.4%}")

    X = df[NUMERIC_FEATURES + CATEGORICAL_FEATURES]
    y = df[TARGET].values

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, stratify=y, random_state=RANDOM_SEED
    )
    print(f"Train fraud rate: {y_train.mean():.4%}  |  Test fraud rate: {y_test.mean():.4%}")

    preprocessor = build_preprocessor()
    X_train_enc = preprocessor.fit_transform(X_train)
    X_test_enc = preprocessor.transform(X_test)

    results = {}

    # ---- Naive baseline (accuracy-is-misleading demonstration) ----
    naive = naive_baseline_report(y_test)
    results["naive_baseline"] = naive

    # ---- Model 1: Logistic Regression with class_weight="balanced" ----
    # This technique re-weights the loss function so mistakes on the rare
    # fraud class cost more, without altering the training data itself.
    logreg = LogisticRegression(
        class_weight="balanced", max_iter=1000, random_state=RANDOM_SEED
    )
    logreg.fit(X_train_enc, y_train)
    logreg_proba = logreg.predict_proba(X_test_enc)[:, 1]
    logreg_pred = (logreg_proba >= 0.5).astype(int)
    results["logistic_regression"] = evaluate_model(
        "Logistic Regression (class_weight=balanced)", y_test, logreg_pred, logreg_proba
    )

    # ---- Model 2: RandomForest trained on SMOTE-resampled training data ----
    # SMOTE synthesizes new minority-class (fraud) examples by interpolating
    # between existing fraud cases' nearest neighbors, so the model sees a
    # more balanced class distribution during training. Applied to TRAIN ONLY
    # so the test set stays a realistic, untouched sample.
    print("\nApplying SMOTE to training data...")
    smote = SMOTE(random_state=RANDOM_SEED)
    X_train_res, y_train_res = smote.fit_resample(X_train_enc, y_train)
    print(f"Post-SMOTE training class balance: "
          f"{np.bincount(y_train_res)} (0=not fraud, 1=fraud)")

    rf = RandomForestClassifier(
        n_estimators=300, max_depth=12, min_samples_leaf=3,
        n_jobs=-1, random_state=RANDOM_SEED,
    )
    rf.fit(X_train_res, y_train_res)
    rf_proba = rf.predict_proba(X_test_enc)[:, 1]
    rf_pred = (rf_proba >= 0.5).astype(int)
    results["random_forest_smote"] = evaluate_model(
        "Random Forest (trained on SMOTE-resampled data)", y_test, rf_pred, rf_proba
    )

    # ---- Model 3: RandomForest with class_weight="balanced" (no SMOTE) ----
    # for comparison, to show SMOTE vs. class-weighting on the same model.
    rf_bal = RandomForestClassifier(
        n_estimators=300, max_depth=12, min_samples_leaf=3,
        class_weight="balanced", n_jobs=-1, random_state=RANDOM_SEED,
    )
    rf_bal.fit(X_train_enc, y_train)
    rf_bal_proba = rf_bal.predict_proba(X_test_enc)[:, 1]
    rf_bal_pred = (rf_bal_proba >= 0.5).astype(int)
    results["random_forest_class_weight"] = evaluate_model(
        "Random Forest (class_weight=balanced, no SMOTE)", y_test, rf_bal_pred, rf_bal_proba
    )

    # ---- Pick best model by PR-AUC (the right metric under imbalance) ----
    candidates = {
        "logistic_regression": (logreg, logreg_proba),
        "random_forest_smote": (rf, rf_proba),
        "random_forest_class_weight": (rf_bal, rf_bal_proba),
    }
    best_name = max(
        candidates.keys(), key=lambda k: results[k]["pr_auc"]
    )
    best_model, best_proba = candidates[best_name]
    print(f"\nBest model by PR-AUC: {best_name} (PR-AUC={results[best_name]['pr_auc']:.4f})")

    # Choose an operating threshold: best recall subject to precision >= 0.5
    threshold = pick_threshold_for_target_precision(y_test, best_proba, min_precision=0.5)
    thresholded_pred = (best_proba >= threshold).astype(int)
    thresholded_metrics = evaluate_model(
        f"{best_name} @ chosen threshold={threshold:.3f}", y_test, thresholded_pred, best_proba
    )
    results["best_model_at_chosen_threshold"] = thresholded_metrics
    results["chosen_threshold"] = threshold
    results["best_model_name"] = best_name

    # ---- Persist model + preprocessing + metadata ----
    artifact = {
        "preprocessor": preprocessor,
        "model": best_model,
        "model_name": best_name,
        "threshold": threshold,
        "numeric_features": NUMERIC_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "merchant_categories": sorted(df["merchant_category"].unique().tolist()),
    }
    joblib.dump(artifact, MODEL_PATH)
    print(f"\nSaved best model ({best_name}) -> {MODEL_PATH}")

    with open(REPORT_PATH, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Saved full metrics report -> {REPORT_PATH}")

    print(f"\nTotal runtime: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
