"""#60 Loyalty and referral program engine: points on purchase, tier
thresholds, and referral bonuses."""
from __future__ import annotations

from dataclasses import dataclass, field

TIERS = [(0, "Bronze"), (500, "Silver"), (2000, "Gold"), (5000, "Platinum")]


@dataclass
class LoyaltyAccount:
    customer_name: str
    points: int = 0
    referrals: list[str] = field(default_factory=list)

    @property
    def tier(self) -> str:
        current = TIERS[0][1]
        for threshold, name in TIERS:
            if self.points >= threshold:
                current = name
        return current


def earn_points(account: LoyaltyAccount, purchase_amount: float, points_per_rupee: float = 0.1) -> int:
    earned = int(purchase_amount * points_per_rupee)
    account.points += earned
    return earned


def redeem_points(account: LoyaltyAccount, points_to_redeem: int) -> float:
    """Returns rupee value redeemed. Raises if insufficient points."""
    if points_to_redeem > account.points:
        raise ValueError(f"Insufficient points: have {account.points}, tried to redeem {points_to_redeem}")
    account.points -= points_to_redeem
    return round(points_to_redeem * 0.5, 2)  # 1 point = Rs 0.50, configurable in a real deployment


def record_referral(referrer: LoyaltyAccount, referred_customer_name: str, bonus_points: int = 100) -> None:
    referrer.referrals.append(referred_customer_name)
    referrer.points += bonus_points
