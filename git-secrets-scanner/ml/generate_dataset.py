"""Generates a small synthetic labeled dataset of (secret_value, context_line,
base_severity, label) tuples for training the false-positive-reduction
classifier. label = 1 means "likely a real leaked secret", 0 means "likely a
false positive" (test fixture, placeholder, low-entropy noise, etc).

This is intentionally synthetic and small (a few hundred rows) -- the goal is
a lightweight demonstration of ML-assisted triage on top of regex/entropy
detection, not a production-grade secret classifier trained on real leaks.
"""

import csv
import os
import random
import re
import string

random.seed(42)

OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset.csv")


def random_token(length, alphabet=string.ascii_letters + string.digits):
    return "".join(random.choice(alphabet) for _ in range(length))


def random_b64ish_token(length):
    alphabet = string.ascii_letters + string.digits + "+/"
    return "".join(random.choice(alphabet) for _ in range(length))


def build_positive_examples():
    """Realistic-looking (but fake) high-entropy secrets in production-like
    contexts. These should score as REAL secrets (label=1)."""
    rows = []
    contexts_secret = [
        "aws_secret_access_key = \"{token}\"",
        "AWS_SECRET_ACCESS_KEY={token}",
        "api_key: \"{token}\"",
        "API_KEY = '{token}'",
        "self.stripe_secret = \"{token}\"",
        "github_token = \"{token}\"",
        "client_secret: '{token}'",
        "DATABASE_PASSWORD=\"{token}\"",
        "password = \"{token}\"",
        "auth_token = \"{token}\"",
        "SLACK_BOT_TOKEN = \"{token}\"",
        "private_key = \"{token}\"",
        "access_token: {token}",
        "config.set('secret_key', '{token}')",
        "headers['Authorization'] = 'Bearer {token}'",
    ]
    for ctx_template in contexts_secret:
        for _ in range(12):
            length = random.choice([20, 24, 32, 40, 48])
            token = random_b64ish_token(length)
            line = ctx_template.format(token=token)
            rows.append((token, line, random.choice(["critical", "high", "medium"]), 1))

    # A handful of AWS-style and GitHub-style fake-but-realistic keys
    for _ in range(15):
        token = "AKIA" + random_token(16, string.ascii_uppercase + string.digits)
        line = f"aws_access_key_id = \"{token}\""
        rows.append((token, line, "critical", 1))
    for _ in range(15):
        token = "ghp_" + random_token(36)
        line = f"GITHUB_TOKEN=\"{token}\""
        rows.append((token, line, "critical", 1))

    return rows


def build_negative_examples():
    """Placeholder / example / low-entropy / test-fixture strings that a
    naive regex+entropy scanner would flag but which are NOT real secrets.
    These should score LOW (label=0)."""
    rows = []

    placeholder_templates = [
        "api_key = \"YOUR_API_KEY_HERE\"",
        "password = \"changeme\"",
        "password = \"test1234\"",
        "SECRET_KEY = \"example-secret-key-do-not-use\"",
        "api_key: \"<INSERT_YOUR_KEY>\"",
        "token = \"xxxxxxxxxxxxxxxxxxxxxxxx\"",
        "aws_access_key_id = \"AKIAFAKEFAKEFAKEFAKE\"",
        "password = \"password123\"",  # low diversity, common word, still label 0 for demo simplicity
        "client_secret = \"{{CLIENT_SECRET}}\"",
        "auth_token = \"REDACTED\"",
        "api_key = \"sample_key_1234567890\"",
        "password: 'dummy_password'",
        "secret = \"placeholder_secret_value\"",
        "token = \"test-token-not-real-1234567890\"",
        "api_key = \"todo_replace_before_deploy\"",
    ]
    quoted_re = re.compile(r"[\"']([^\"']+)[\"']")
    for line in placeholder_templates:
        match = quoted_re.search(line)
        value = match.group(1) if match else line
        for _ in range(6):
            rows.append((value, line, random.choice(["medium", "low"]), 0))

    # Low-entropy repetitive strings / UUIDs / hashes in test contexts
    for _ in range(20):
        value = "0" * random.randint(20, 40)
        rows.append((value, f"id = \"{value}\"", "low", 0))
    for _ in range(20):
        value = random.choice(["a", "x", "1"]) * random.randint(16, 32)
        rows.append((value, f"test_value = \"{value}\"", "low", 0))
    for _ in range(20):
        # UUID-like, moderate entropy but common non-secret identifier
        value = "-".join(random_token(n, string.hexdigits.lower()[:16]) for n in (8, 4, 4, 4, 12))
        rows.append((value, f"request_id = \"{value}\"  # test fixture", "low", 0))
    for _ in range(20):
        # git commit-hash-like hex strings
        value = random_token(40, "0123456789abcdef")
        rows.append((value, f"# see commit {value} for details", "low", 0))
    for _ in range(15):
        # example.com / documentation style tokens
        value = random_b64ish_token(random.choice([20, 28, 32]))
        rows.append((value, f"# example: api_key = \"{value}\" (sample from docs, not real)", "medium", 0))

    return rows


def main():
    rows = build_positive_examples() + build_negative_examples()
    random.shuffle(rows)

    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["secret_value", "context_line", "base_severity", "label"])
        writer.writerows(rows)

    n_pos = sum(1 for r in rows if r[3] == 1)
    n_neg = sum(1 for r in rows if r[3] == 0)
    print(f"Wrote {len(rows)} rows to {OUTPUT_PATH} ({n_pos} positive / {n_neg} negative)")


if __name__ == "__main__":
    main()
