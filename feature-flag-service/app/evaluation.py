"""Flag evaluation logic: targeting rules + consistent-hash rollout percentage."""
import hashlib
from app.models import FeatureFlag


def _bucket(flag_name: str, user_id: str) -> int:
    """
    Deterministically map (flag_name, user_id) to an integer in [0, 100).

    Using md5 of "<flag_name>:<user_id>" guarantees the SAME user_id always
    lands in the same bucket for a given flag (consistent hashing), independent
    of process restarts, so repeated evaluate calls are stable.
    """
    key = f"{flag_name}:{user_id}".encode("utf-8")
    digest = hashlib.md5(key).hexdigest()
    # Use first 8 hex chars (32 bits) as integer, then mod 100.
    return int(digest[:8], 16) % 100


def evaluate_flag(flag: FeatureFlag, user_id: str | None, environment: str | None) -> tuple[bool, str]:
    """Returns (enabled, reason)."""
    if not flag.enabled:
        return False, "flag is disabled"

    rules = flag.get_targeting_rules()

    # Environment restriction: if environments list is non-empty, only allow those.
    envs = rules.get("environments") or []
    if envs and (environment is None or environment not in envs):
        return False, f"environment '{environment}' not in allowed environments {envs}"

    # Explicit user targeting: if user_id is in the allow list, always on.
    user_ids = rules.get("user_ids") or []
    if user_id is not None and user_id in user_ids:
        return True, "user_id explicitly targeted"

    # Rollout percentage via consistent hashing.
    if flag.rollout_percentage >= 100:
        return True, "rollout at 100%"
    if flag.rollout_percentage <= 0:
        return False, "rollout at 0%"

    if user_id is None:
        # No user_id provided: cannot bucket deterministically -> treat as not enabled
        # unless rollout is 100 (handled above).
        return False, "no user_id provided for percentage rollout"

    bucket = _bucket(flag.name, user_id)
    if bucket < flag.rollout_percentage:
        return True, f"user bucket {bucket} < rollout {flag.rollout_percentage}%"
    return False, f"user bucket {bucket} >= rollout {flag.rollout_percentage}%"
