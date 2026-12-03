"""Feature extraction shared by ml/train_model.py (training) and
secrets_scanner/classifier.py (inference). Keeping this in one place
guarantees train/serve feature parity.
"""

import re

from secrets_scanner.entropy import char_class_diversity, shannon_entropy, unique_char_ratio

FEATURE_NAMES = [
    "length",
    "entropy",
    "char_class_diversity",
    "unique_char_ratio",
    "digit_ratio",
    "has_context_keyword",
    "has_test_keyword",
    "has_placeholder_pattern",
    "base_severity_score",
]

_CONTEXT_KEYWORDS = re.compile(
    r"(?i)(secret|password|passwd|token|api[_-]?key|access[_-]?key|private[_-]?key|"
    r"auth|credential|client[_-]?secret)"
)
_TEST_KEYWORDS = re.compile(
    r"(?i)(example|sample|dummy|placeholder|changeme|your[_-]?key|xxx+|"
    r"redacted|<[a-z_]+>|\{\{.*\}\}|insert[_-]?key|todo|not[_-]?real)"
)
_PLACEHOLDER_PATTERN = re.compile(
    r"^(0+|1+|x+|X+|a+|A+|\*+)$|^(000000|123456|abcdef)"
)

_SEVERITY_SCORE = {"critical": 1.0, "high": 0.75, "medium": 0.5, "low": 0.25}


def extract_features(secret_value: str, context_line: str, base_severity: str = "medium") -> list:
    """Build a numeric feature vector for a candidate secret string.

    secret_value: the matched secret substring (e.g. the token itself).
    context_line: the full source line the secret was found on (for keyword
        signals like "password" vs "example"/"test").
    base_severity: the severity assigned by the regex detector that found it,
        used as a weak prior signal for the classifier.
    """
    length = len(secret_value)
    entropy = shannon_entropy(secret_value)
    diversity = char_class_diversity(secret_value)
    unique_ratio = unique_char_ratio(secret_value)
    digit_ratio = (sum(c.isdigit() for c in secret_value) / length) if length else 0.0
    has_context = 1.0 if _CONTEXT_KEYWORDS.search(context_line) else 0.0
    has_test = 1.0 if _TEST_KEYWORDS.search(context_line) or _TEST_KEYWORDS.search(secret_value) else 0.0
    has_placeholder = 1.0 if _PLACEHOLDER_PATTERN.match(secret_value) else 0.0
    severity_score = _SEVERITY_SCORE.get(base_severity, 0.5)

    return [
        float(length),
        float(entropy),
        float(diversity),
        float(unique_ratio),
        float(digit_ratio),
        has_context,
        has_test,
        has_placeholder,
        severity_score,
    ]
