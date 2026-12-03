"""Unit tests for the consistent-hashing rollout evaluation logic."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.evaluation import evaluate_flag
from app.models import FeatureFlag


def make_flag(**kwargs):
    defaults = dict(name="f", description="", enabled=True, rollout_percentage=50,
                     targeting_rules="{}")
    defaults.update(kwargs)
    flag = FeatureFlag(**defaults)
    return flag


def test_disabled_flag_always_false():
    flag = make_flag(enabled=False, rollout_percentage=100)
    enabled, _ = evaluate_flag(flag, user_id="u1", environment=None)
    assert enabled is False


def test_100_percent_always_true():
    flag = make_flag(rollout_percentage=100)
    for uid in ["a", "b", "c"]:
        enabled, _ = evaluate_flag(flag, user_id=uid, environment=None)
        assert enabled is True


def test_0_percent_always_false():
    flag = make_flag(rollout_percentage=0)
    for uid in ["a", "b", "c"]:
        enabled, _ = evaluate_flag(flag, user_id=uid, environment=None)
        assert enabled is False


def test_consistent_per_user():
    flag = make_flag(rollout_percentage=50)
    for uid in [f"user-{i}" for i in range(50)]:
        first, _ = evaluate_flag(flag, user_id=uid, environment=None)
        for _ in range(5):
            again, _ = evaluate_flag(flag, user_id=uid, environment=None)
            assert again == first


def test_roughly_half_at_50_percent():
    flag = make_flag(rollout_percentage=50)
    users = [f"user-{i}" for i in range(1000)]
    enabled_count = sum(1 for uid in users if evaluate_flag(flag, uid, None)[0])
    ratio = enabled_count / len(users)
    assert 0.4 < ratio < 0.6, f"expected ~50% enabled, got {ratio:.2%}"


def test_environment_targeting():
    flag = make_flag(rollout_percentage=100,
                      targeting_rules='{"environments": ["staging"]}')
    enabled, _ = evaluate_flag(flag, user_id="u1", environment="staging")
    assert enabled is True
    enabled, _ = evaluate_flag(flag, user_id="u1", environment="production")
    assert enabled is False


def test_explicit_user_targeting_overrides_rollout():
    flag = make_flag(rollout_percentage=0,
                      targeting_rules='{"user_ids": ["vip-user"]}')
    enabled, _ = evaluate_flag(flag, user_id="vip-user", environment=None)
    assert enabled is True
    enabled, _ = evaluate_flag(flag, user_id="other-user", environment=None)
    assert enabled is False
