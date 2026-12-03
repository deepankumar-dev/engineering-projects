"""
Generates a synthetic "loan approval" tabular dataset with realistic,
correlated features and a binary target (loan approved / denied).

The target is generated from a hand-crafted scoring function so that the
features have genuine, learnable, and explainable relationships with the
outcome (e.g. higher income and credit score increase approval odds, high
existing debt lowers it). This makes the SHAP explanations meaningful
instead of showing importance for pure noise.

Run:
    python make_dataset.py
Produces:
    data/loan_approval.csv
"""

import numpy as np
import pandas as pd

RNG_SEED = 42
N_ROWS = 3000


def generate_loan_dataset(n_rows: int = N_ROWS, seed: int = RNG_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)

    age = rng.integers(21, 70, size=n_rows)

    # Income correlated loosely with age (career progression), with noise.
    base_income = 25000 + (age - 21) * 900
    income = base_income + rng.normal(0, 15000, size=n_rows)
    income = np.clip(income, 12000, 250000)

    # Credit score: correlated with income and age, plus noise.
    credit_score = (
        550
        + (income / 250000) * 250
        + (age - 21) * 0.8
        + rng.normal(0, 40, size=n_rows)
    )
    credit_score = np.clip(credit_score, 300, 850)

    # Years employed, capped by (age - 18).
    max_years = np.clip(age - 18, 0, None)
    years_employed = rng.uniform(0, 1, size=n_rows) * max_years
    years_employed = np.clip(years_employed, 0, 45)

    # Loan amount requested.
    loan_amount = rng.uniform(1000, 60000, size=n_rows)

    # Existing debt, loosely tied to income.
    existing_debt = np.clip(
        rng.normal(loc=income * 0.15, scale=income * 0.12, size=n_rows), 0, None
    )

    # Debt-to-income ratio (derived feature, genuinely useful for a lender).
    debt_to_income = existing_debt / (income + 1e-6)

    # Number of dependents.
    num_dependents = rng.integers(0, 5, size=n_rows)

    # Home ownership status: 0 = rent, 1 = mortgage, 2 = own.
    home_ownership = rng.choice([0, 1, 2], size=n_rows, p=[0.45, 0.35, 0.20])

    # Employment type: 0 = unemployed, 1 = part-time, 2 = full-time, 3 = self-employed.
    employment_type = rng.choice([0, 1, 2, 3], size=n_rows, p=[0.05, 0.15, 0.65, 0.15])

    # Number of previous loan defaults.
    num_defaults = rng.choice(
        [0, 1, 2, 3], size=n_rows, p=[0.75, 0.15, 0.07, 0.03]
    )

    # ---- Scoring function that drives the (latent) approval probability ----
    score = (
        0.0
        + 0.000018 * income
        + 0.011 * credit_score
        + 0.05 * years_employed
        - 0.00004 * loan_amount
        - 6.0 * debt_to_income
        - 0.9 * num_defaults
        - 0.08 * num_dependents
        + 0.35 * (employment_type == 2)  # full-time employment bonus
        + 0.15 * (employment_type == 3)  # self-employed smaller bonus
        - 0.4 * (employment_type == 0)  # unemployed penalty
        + 0.10 * (home_ownership == 2)  # owns home bonus
        - 5.7
    )

    noise = rng.normal(0, 1.0, size=n_rows)
    prob_approved = 1 / (1 + np.exp(-(score + noise)))
    approved = (prob_approved > 0.5).astype(int)

    df = pd.DataFrame(
        {
            "age": age,
            "income": income.round(2),
            "credit_score": credit_score.round(0).astype(int),
            "years_employed": years_employed.round(1),
            "loan_amount": loan_amount.round(2),
            "existing_debt": existing_debt.round(2),
            "debt_to_income": debt_to_income.round(4),
            "num_dependents": num_dependents,
            "home_ownership": home_ownership,
            "employment_type": employment_type,
            "num_defaults": num_defaults,
            "loan_approved": approved,
        }
    )
    return df


if __name__ == "__main__":
    df = generate_loan_dataset()
    out_path = "data/loan_approval.csv"
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(df)} rows to {out_path}")
    print(df["loan_approved"].value_counts(normalize=True))
    print(df.describe())
