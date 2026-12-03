"""Loads the trained scikit-learn logistic regression model and scores
candidate findings. Falls back to a transparent heuristic score if the
model file or scikit-learn itself is unavailable, so the scanner always
produces output even in a minimal environment.
"""

import os
import pickle

from secrets_scanner.features import extract_features

_MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ml", "model.pkl")

_model = None
_model_load_attempted = False


def _load_model():
    global _model, _model_load_attempted
    if _model_load_attempted:
        return _model
    _model_load_attempted = True
    if os.path.exists(_MODEL_PATH):
        try:
            with open(_MODEL_PATH, "rb") as f:
                _model = pickle.load(f)
        except Exception:
            _model = None
    return _model


def _heuristic_score(features: list) -> float:
    """Fallback scorer used if the ML model can't be loaded. Mirrors the
    intuition the ML model is trained on: high entropy + context keywords +
    no test/placeholder markers => likely a real secret.
    """
    (length, entropy, diversity, unique_ratio, digit_ratio,
     has_context, has_test, has_placeholder, severity_score) = features

    score = 0.0
    score += min(entropy / 4.5, 1.0) * 0.35
    score += (diversity / 4.0) * 0.15
    score += has_context * 0.25
    score += severity_score * 0.15
    score += min(length / 40.0, 1.0) * 0.10
    score -= has_test * 0.55
    score -= has_placeholder * 0.6
    return max(0.0, min(1.0, score))


def score_finding(secret_value: str, context_line: str, base_severity: str = "medium") -> float:
    """Return a confidence score in [0, 1] that secret_value is a real,
    leaked secret (as opposed to a false positive / test fixture)."""
    features = extract_features(secret_value, context_line, base_severity)

    model = _load_model()
    if model is not None:
        try:
            proba = model.predict_proba([features])[0]
            # class 1 == "real secret"
            return float(proba[1])
        except Exception:
            pass

    return _heuristic_score(features)


def using_ml_model() -> bool:
    """True if a trained scikit-learn model was successfully loaded."""
    return _load_model() is not None
