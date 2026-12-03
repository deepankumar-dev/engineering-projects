"""
Shared helpers for computing SHAP explanations, written so they work across
different shap library versions (older versions return a list of per-class
arrays from `TreeExplainer.shap_values`; newer versions return a single
ndarray of shape (n_samples, n_features, n_classes)).
"""

import numpy as np
import shap


def get_class1_shap_values(explainer, X):
    """Return (shap_values_2d, expected_value_scalar) for the positive class (1).

    shap_values_2d has shape (n_rows, n_features).
    """
    raw = explainer.shap_values(X)
    expected_value = explainer.expected_value

    if isinstance(raw, list):
        # Older shap: list of arrays, one per class.
        sv = raw[1] if len(raw) > 1 else raw[0]
        ev = expected_value[1] if isinstance(expected_value, (list, np.ndarray)) and len(np.atleast_1d(expected_value)) > 1 else expected_value
    else:
        raw = np.asarray(raw)
        if raw.ndim == 3:
            # (n_rows, n_features, n_classes)
            sv = raw[:, :, 1]
            ev = expected_value[1] if isinstance(expected_value, (list, np.ndarray)) and len(np.atleast_1d(expected_value)) > 1 else expected_value
        else:
            # (n_rows, n_features) - regression or already binary
            sv = raw
            ev = expected_value if np.isscalar(expected_value) else np.atleast_1d(expected_value)[0]

    return sv, float(np.atleast_1d(ev)[0]) if not np.isscalar(ev) else float(ev)
