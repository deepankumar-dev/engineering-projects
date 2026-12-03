"""Regex-based secret detectors.

Each entry in PATTERNS defines a named secret type, a compiled regex used to
find candidate matches, and a base severity. Some patterns capture the whole
match as the "secret" (e.g. AWS key IDs); others are generic (e.g. a
"password = ..." assignment) and rely more heavily on the entropy check and
the ML classifier to filter noise.
"""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PatternDef:
    name: str
    regex: re.Pattern
    severity: str  # "critical" | "high" | "medium" | "low"
    description: str


def _p(pattern: str) -> re.Pattern:
    return re.compile(pattern)


PATTERNS = [
    PatternDef(
        name="aws_access_key_id",
        regex=_p(r"\b(?:A3T[A-Z0-9]|AKIA|AGPA|AIDA|AROA|AIPA|ANPA|ANVA|ASIA)[A-Z0-9]{16}\b"),
        severity="critical",
        description="AWS Access Key ID",
    ),
    PatternDef(
        name="aws_secret_access_key",
        regex=_p(r"(?i)aws_secret_access_key\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{40})['\"]?"),
        severity="critical",
        description="AWS Secret Access Key",
    ),
    PatternDef(
        name="github_token",
        regex=_p(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{36,255}\b"),
        severity="critical",
        description="GitHub Personal Access / App Token",
    ),
    PatternDef(
        name="slack_token",
        regex=_p(r"\bxox[baprs]-[A-Za-z0-9-]{10,72}\b"),
        severity="high",
        description="Slack API Token",
    ),
    PatternDef(
        name="slack_webhook",
        regex=_p(r"https://hooks\.slack\.com/services/T[A-Za-z0-9]+/B[A-Za-z0-9]+/[A-Za-z0-9]+"),
        severity="high",
        description="Slack Incoming Webhook URL",
    ),
    PatternDef(
        name="google_api_key",
        regex=_p(r"\bAIza[0-9A-Za-z\-_]{35}\b"),
        severity="high",
        description="Google API Key",
    ),
    PatternDef(
        name="stripe_key",
        regex=_p(r"\b(?:sk|pk|rk)_(?:live|test)_[0-9a-zA-Z]{16,99}\b"),
        severity="critical",
        description="Stripe API Key",
    ),
    PatternDef(
        name="private_key_block",
        regex=_p(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
        severity="critical",
        description="Private Key (PEM block)",
    ),
    PatternDef(
        name="jwt_token",
        regex=_p(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        severity="medium",
        description="JSON Web Token (JWT)",
    ),
    PatternDef(
        name="generic_api_key_assignment",
        regex=_p(
            r"(?i)\b(api[_-]?key|apikey|secret[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret)"
            r"\s*[:=]\s*['\"]([A-Za-z0-9\-_/+=]{12,80})['\"]"
        ),
        severity="high",
        description="Generic API key / token assignment",
    ),
    PatternDef(
        name="hardcoded_password",
        regex=_p(
            r"(?i)(password|passwd|pwd|db[_-]?pass)\s*[:=]\s*['\"]([^'\"\s]{4,64})['\"]"
        ),
        severity="medium",
        description="Hardcoded password assignment",
    ),
    PatternDef(
        name="db_connection_string",
        regex=_p(
            r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^:\s]+:[^@\s]+@[^\s'\"]+"
        ),
        severity="high",
        description="Database connection string with embedded credentials",
    ),
    PatternDef(
        name="generic_high_entropy_string",
        # A long base64/hex-ish looking blob assigned to a variable, used as a
        # catch-all for secrets that don't match a known vendor format. The
        # entropy check + ML classifier do the heavy lifting of separating
        # real secrets from things like hashes of test data or UUIDs.
        regex=_p(r"['\"]([A-Za-z0-9+/_\-]{24,100})['\"]"),
        severity="low",
        description="Generic high-entropy string literal",
    ),
]
