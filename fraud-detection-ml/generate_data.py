"""
generate_data.py
-----------------
Generates a SYNTHETIC credit card transaction dataset with realistic fraud
patterns and a severe class imbalance (~0.5-2% fraud rate), similar in spirit
to real-world card fraud data.

This is NOT real transaction data. It is created purely with numpy/pandas
distributions, tuned so that fraud correlates with a handful of engineered
signals (large amount, odd hour, far from home, foreign transaction, high-risk
merchant category, etc.) the same way it tends to in the real world. See the
README for the full rationale (avoiding PII / licensing issues with real card
data while still exercising the imbalanced-classification technique).
"""

import numpy as np
import pandas as pd

RANDOM_SEED = 42

MERCHANT_CATEGORIES = [
    "grocery", "restaurant", "gas_station", "online_retail", "electronics",
    "travel", "entertainment", "utilities", "pharmacy", "jewelry",
    "cash_advance", "crypto_exchange",
]

# Baseline risk weight per merchant category (higher = more fraud-prone)
CATEGORY_FRAUD_WEIGHT = {
    "grocery": 0.2, "restaurant": 0.2, "gas_station": 0.3,
    "online_retail": 0.8, "electronics": 1.2, "travel": 1.0,
    "entertainment": 0.5, "utilities": 0.1, "pharmacy": 0.2,
    "jewelry": 1.8, "cash_advance": 2.5, "crypto_exchange": 2.8,
}


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def generate_transactions(n_transactions: int = 150_000,
                           fraud_rate: float = 0.012,
                           random_seed: int = RANDOM_SEED) -> pd.DataFrame:
    """Generate a synthetic transaction dataset.

    Parameters
    ----------
    n_transactions : total number of transactions to generate
    fraud_rate : approximate target positive (fraud) rate (0.5%-2% typical)
    random_seed : seed for reproducibility

    Returns
    -------
    pandas.DataFrame with engineered features and a binary `is_fraud` label.
    """
    rng = np.random.default_rng(random_seed)
    n = n_transactions

    # ---- Base (mostly legitimate-looking) feature distributions ----
    merchant_category = rng.choice(MERCHANT_CATEGORIES, size=n)
    category_weight = np.array([CATEGORY_FRAUD_WEIGHT[c] for c in merchant_category])

    # Transaction amount: lognormal, with heavier tail for high-risk categories
    base_amount = rng.lognormal(mean=3.2, sigma=1.0, size=n)
    amount = base_amount * (1 + 0.15 * (category_weight - 1))
    amount = np.clip(amount, 1, 20000)

    # Time of transaction: hour of day (0-23), most activity daytime
    hour = rng.normal(loc=14, scale=5, size=n) % 24

    # Days since account opened (account tenure)
    account_age_days = rng.exponential(scale=600, size=n).clip(1, 5000)

    # Distance from home (km) - mostly small, occasional large
    distance_from_home_km = rng.exponential(scale=8, size=n)

    # Distance from last transaction (km)
    distance_from_last_txn_km = rng.exponential(scale=5, size=n)

    # Foreign transaction flag (rare)
    is_foreign_transaction = rng.binomial(1, 0.03, size=n)

    # Online transaction flag
    is_online = rng.binomial(1, 0.35, size=n)

    # Number of transactions in the last 24h for this card
    txns_last_24h = rng.poisson(lam=3, size=n)

    # Card-present flag (0 = card not present, e.g. online/phone)
    card_present = np.where(is_online == 1, rng.binomial(1, 0.05, size=n),
                             rng.binomial(1, 0.9, size=n))

    # Cardholder age
    cardholder_age = rng.normal(loc=42, scale=14, size=n).clip(18, 90)

    # Ratio of this amount to the cardholder's typical (rolling avg) spend
    typical_spend = rng.lognormal(mean=3.0, sigma=0.6, size=n)
    amount_to_avg_ratio = amount / np.clip(typical_spend, 1, None)

    # ---- Latent fraud propensity (logistic model) ----
    # Standardize a few continuous drivers for a stable logit scale
    z_amount = (np.log1p(amount) - np.log1p(amount).mean()) / np.log1p(amount).std()
    z_dist_home = (distance_from_home_km - distance_from_home_km.mean()) / distance_from_home_km.std()
    z_dist_last = (distance_from_last_txn_km - distance_from_last_txn_km.mean()) / distance_from_last_txn_km.std()
    z_ratio = (amount_to_avg_ratio - amount_to_avg_ratio.mean()) / amount_to_avg_ratio.std()
    z_category = (category_weight - category_weight.mean()) / category_weight.std()
    is_night = ((hour >= 0) & (hour <= 5)).astype(float)

    logit = (
        -6.2                              # base rate anchor (keeps fraud rare)
        + 1.15 * z_amount
        + 0.55 * z_dist_home
        + 0.35 * z_dist_last
        + 0.70 * z_ratio
        + 0.85 * z_category
        + 1.40 * is_foreign_transaction
        + 0.55 * is_online
        + 0.75 * is_night
        + 0.45 * (card_present == 0).astype(float)
        + 0.30 * (txns_last_24h >= 8).astype(float)
        - 0.25 * (account_age_days / 1000.0)  # older accounts slightly safer
        + rng.normal(0, 0.6, size=n)      # noise so it isn't perfectly separable
    )
    fraud_prob = _sigmoid(logit)

    # Calibrate the base anchor so the realized rate matches `fraud_rate`
    # (simple rescale via quantile shift on the logit).
    target_logit_shift = np.log(fraud_rate / (1 - fraud_rate)) - np.log(
        fraud_prob.mean() / (1 - fraud_prob.mean())
    )
    fraud_prob = _sigmoid(logit + target_logit_shift)

    is_fraud = rng.binomial(1, fraud_prob)

    df = pd.DataFrame({
        "amount": amount.round(2),
        "hour_of_day": hour.round(2),
        "merchant_category": merchant_category,
        "distance_from_home_km": distance_from_home_km.round(2),
        "distance_from_last_txn_km": distance_from_last_txn_km.round(2),
        "is_foreign_transaction": is_foreign_transaction,
        "is_online": is_online,
        "card_present": card_present,
        "txns_last_24h": txns_last_24h,
        "account_age_days": account_age_days.round(0).astype(int),
        "cardholder_age": cardholder_age.round(0).astype(int),
        "amount_to_avg_ratio": amount_to_avg_ratio.round(3),
        "is_fraud": is_fraud,
    })

    return df


if __name__ == "__main__":
    data = generate_transactions()
    out_path = "data/transactions.csv"
    import os
    os.makedirs("data", exist_ok=True)
    data.to_csv(out_path, index=False)
    rate = data["is_fraud"].mean()
    print(f"Generated {len(data):,} synthetic transactions -> {out_path}")
    print(f"Fraud rate: {rate:.4%} ({data['is_fraud'].sum():,} fraud / {len(data):,} total)")
