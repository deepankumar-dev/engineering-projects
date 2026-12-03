"""Trains a lightweight logistic regression classifier that scores a
candidate regex match as "likely a real secret" vs "likely a false
positive", using the synthetic dataset produced by generate_dataset.py.

Usage:
    python ml/generate_dataset.py   # writes ml/dataset.csv
    python ml/train_model.py        # writes ml/model.pkl

The model is deliberately simple (logistic regression over ~9 hand-crafted
features: entropy, length, char-class diversity, context keywords, etc.)
so it stays fast, interpretable, and trainable in well under a second --
appropriate for a lightweight secondary signal layered on top of regex
detection, not a replacement for it.
"""

import csv
import os
import pickle
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from secrets_scanner.features import FEATURE_NAMES, extract_features  # noqa: E402

DATASET_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset.csv")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.pkl")


def load_dataset(path):
    X, y = [], []
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            features = extract_features(
                row["secret_value"], row["context_line"], row["base_severity"]
            )
            X.append(features)
            y.append(int(row["label"]))
    return X, y


def main():
    if not os.path.exists(DATASET_PATH):
        print("Dataset not found, generating synthetic dataset first...")
        import generate_dataset
        generate_dataset.main()

    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import accuracy_score, classification_report

    X, y = load_dataset(DATASET_PATH)
    print(f"Loaded {len(X)} labeled examples ({sum(y)} positive / {len(y) - sum(y)} negative)")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    model = LogisticRegression(max_iter=1000, class_weight="balanced")
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    acc = accuracy_score(y_test, y_pred)
    print(f"\nHold-out accuracy: {acc:.3f}\n")
    print(classification_report(y_test, y_pred, target_names=["false_positive", "real_secret"]))

    print("Feature coefficients (logistic regression, higher = pushes toward 'real secret'):")
    for name, coef in zip(FEATURE_NAMES, model.coef_[0]):
        print(f"  {name:<24} {coef:+.3f}")

    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model, f)
    print(f"\nSaved trained model to {MODEL_PATH}")


if __name__ == "__main__":
    main()
