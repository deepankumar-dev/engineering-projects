"""Shannon entropy and simple character-class helpers used both by the
regex/entropy detector and as ML feature inputs."""

import math
from collections import Counter


def shannon_entropy(s: str) -> float:
    """Return the Shannon entropy (bits/char) of a string. Empty string -> 0.0."""
    if not s:
        return 0.0
    counts = Counter(s)
    length = len(s)
    entropy = 0.0
    for count in counts.values():
        p = count / length
        entropy -= p * math.log2(p)
    return entropy


def char_class_diversity(s: str) -> int:
    """Count how many of {lower, upper, digit, symbol} classes appear in s."""
    classes = 0
    if any(c.islower() for c in s):
        classes += 1
    if any(c.isupper() for c in s):
        classes += 1
    if any(c.isdigit() for c in s):
        classes += 1
    if any(not c.isalnum() for c in s):
        classes += 1
    return classes


def unique_char_ratio(s: str) -> float:
    """Ratio of unique characters to total length. High ratio suggests
    randomness (secrets); low ratio suggests repetitive/placeholder text."""
    if not s:
        return 0.0
    return len(set(s)) / len(s)
