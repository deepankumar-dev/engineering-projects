# Fraud Detection ML

A credit card fraud detection pipeline built to demonstrate the core skill
that matters in real fraud-detection work: **correctly handling severe class
imbalance**, and evaluating models with metrics that actually mean something
when the positive class is ~1% of the data.

It includes:
- A synthetic transaction data generator with realistic fraud correlations.
- A training pipeline (`train.py`) that compares a "naive" baseline, a
  class-weighted Logistic Regression, and Random Forests trained with SMOTE
  and with class-weighting, evaluated with precision/recall/F1/PR-AUC/ROC-AUC.
- A FastAPI demo service (`app.py`) that scores a transaction and returns a
  fraud probability + flag decision.

## Why this dataset is synthetic

This project uses a **synthetically generated** dataset
(`generate_data.py`), not a real credit card dataset. This is deliberate:

- Real transaction data is sensitive PII and/or licensed (e.g. the popular
  Kaggle "Credit Card Fraud" dataset is anonymized/PCA-transformed precisely
  because raw fields can't be shared).
- Using synthetic data avoids any licensing or privacy concerns while still
  letting the project demonstrate the full pipeline end-to-end, including
  realistic feature correlations engineered on purpose:
  - Higher amounts, foreign transactions, "card not present" (online) txns,
    large distances from home/last transaction, high-risk merchant
    categories (`cash_advance`, `crypto_exchange`, `jewelry`), late-night
    hours, and a high amount-to-average-spend ratio all *increase* the
    probability of fraud in the generator (via a logistic latent-risk
    model), the same way they tend to correlate with fraud in the real
    world.
  - Random noise is added so classes are not perfectly separable — a
    trivial rule-based classifier can't get 100% accuracy, which keeps the
    modeling problem realistic.
- The generator targets a **~1.5% fraud rate** (configurable, realistic
  range is 0.5%-2%), matching how rare fraud actually is in production
  transaction streams.

**This is not real financial data and should not be treated as such.**

## Why accuracy is the wrong metric here

With ~98.4% of transactions being legitimate, a model that predicts
"not fraud" for *every single transaction* gets:

| Metric | Naive "always not-fraud" baseline |
|---|---|
| Accuracy | **98.39%** |
| Recall | **0.0%** |
| Precision | 0.0% (undefined, no positive predictions) |

98.4% accuracy sounds great and is completely useless — it catches zero
fraud. This is why the pipeline reports (and selects models by):

- **Precision** — of the transactions we flag, how many are actually fraud
  (controls false-positive/customer-friction cost).
- **Recall** — of all the fraud that happened, how much did we catch
  (controls how much fraud loss slips through).
- **F1** — harmonic mean of the two, at a fixed threshold.
- **PR-AUC (average precision)** — threshold-independent summary of the
  precision/recall trade-off; this is the standard metric for rare-event /
  imbalanced classification because, unlike ROC-AUC, it isn't inflated by
  the huge number of easy true negatives.
- **ROC-AUC** — reported too, but as a secondary metric, since it can look
  deceptively strong even for weak models on highly imbalanced data.
- **Confusion matrix** — makes false positives vs. false negatives explicit.

## How class imbalance is handled

Two complementary techniques are implemented and compared on the same
train/test split (imbalance handling is applied to the **training set
only** — the test set is left untouched so evaluation reflects real-world
class proportions):

1. **`class_weight="balanced"`** (Logistic Regression and one Random
   Forest variant) — re-weights the loss function so misclassifying a rare
   fraud case costs proportionally more than misclassifying a common
   legitimate transaction. Cheap, no data duplication, works well with
   linear models.
2. **SMOTE (Synthetic Minority Over-sampling Technique)** (second Random
   Forest variant, via `imbalanced-learn`) — synthesizes new minority-class
   (fraud) training examples by interpolating between real fraud cases and
   their nearest neighbors in feature space, producing a balanced training
   set without simply duplicating rows (which would just make the model
   memorize a handful of examples).

Both are shown side by side in the training report so the trade-off is
visible rather than assumed.

## Actual results (from a real run of `train.py`)

Dataset: 150,000 synthetic transactions, 1.61% fraud rate, stratified
75/25 train/test split.

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC |
|---|---|---|---|---|---|
| Naive "always not-fraud" | 0.00 | 0.00 | 0.00 | n/a | n/a |
| Logistic Regression (`class_weight=balanced`) | 0.123 | **0.831** | 0.214 | **0.495** | 0.939 |
| Random Forest + SMOTE | 0.176 | 0.651 | 0.278 | 0.359 | 0.927 |
| Random Forest (`class_weight=balanced`) | 0.206 | 0.648 | 0.312 | 0.387 | 0.929 |

The pipeline selects the best model by **PR-AUC** (the imbalance-appropriate
metric), which was **Logistic Regression**. At its default 0.5 decision
threshold it favors recall heavily (83% recall, but many false positives).
`train.py` then searches the precision/recall curve for a threshold that
gets the best recall subject to precision ≥ 0.5, landing on
**threshold ≈ 0.965**, which gives:

| Metric | Value |
|---|---|
| Precision | 0.500 |
| Recall | 0.493 |
| F1 | 0.496 |
| PR-AUC | 0.495 |
| ROC-AUC | 0.939 |

That threshold and the fitted preprocessing pipeline are what get saved to
`models/fraud_model.joblib` and served by the API. In a real deployment the
operating threshold would be tuned against the business's actual cost of a
missed fraud vs. the cost of a false alarm — the point of PR-AUC is that it
lets you compare models independent of that choice, and the threshold
search shows how you'd pick an operating point once you have decided.

Full metrics (including confusion matrices) for every model are saved to
`reports/metrics_report.json` after each training run.

## Project structure

```
fraud-detection-ml/
├── generate_data.py       # synthetic dataset generator
├── train.py                # training + evaluation pipeline, saves best model
├── app.py                  # FastAPI demo scoring service
├── requirements.txt
├── data/                   # generated CSV (not committed, regenerate it)
├── models/                 # saved model artifact (fraud_model.joblib)
└── reports/                # metrics_report.json from the last training run
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
```

## Train the model

```bash
python train.py
```

This will:
1. Generate `data/transactions.csv` if it doesn't already exist (or reuse it
   if present — delete the file to regenerate).
2. Split, preprocess, and train the naive baseline + 3 real models.
3. Print precision/recall/F1/PR-AUC/ROC-AUC/confusion matrix for each.
4. Save the best model (by PR-AUC) to `models/fraud_model.joblib`.
5. Save the full comparison to `reports/metrics_report.json`.

To force a fresh synthetic dataset: `rm data/transactions.csv && python train.py`
(or just run `python generate_data.py` directly).

## Run the demo API

```bash
uvicorn app:app --reload --port 8001
```

(Port 8001 is used in these examples because 8000 is a common default that
may already be in use — any free port works, just update the URL below to
match.)

Docs available at `http://127.0.0.1:8001/docs` (interactive Swagger UI).

### Example request

```bash
curl -X POST http://127.0.0.1:8001/predict \
  -H "Content-Type: application/json" \
  -d '{
    "amount": 1450.00,
    "hour_of_day": 3.5,
    "merchant_category": "crypto_exchange",
    "distance_from_home_km": 320.0,
    "distance_from_last_txn_km": 280.0,
    "is_foreign_transaction": 1,
    "is_online": 1,
    "card_present": 0,
    "txns_last_24h": 9,
    "account_age_days": 45,
    "cardholder_age": 34,
    "amount_to_avg_ratio": 6.2
  }'
```

### Example response (actual output from a real run)

```json
{"fraud_probability":1.0,"is_flagged":true,"threshold_used":0.965285459546446,"model_name":"logistic_regression"}
```

And a low-risk transaction for contrast:

```bash
curl -X POST http://127.0.0.1:8001/predict \
  -H "Content-Type: application/json" \
  -d '{
    "amount": 42.50,
    "hour_of_day": 12.0,
    "merchant_category": "grocery",
    "distance_from_home_km": 3.0,
    "distance_from_last_txn_km": 1.5,
    "is_foreign_transaction": 0,
    "is_online": 0,
    "card_present": 1,
    "txns_last_24h": 2,
    "account_age_days": 900,
    "cardholder_age": 45,
    "amount_to_avg_ratio": 1.1
  }'
```

```json
{"fraud_probability":0.01412,"is_flagged":false,"threshold_used":0.965285459546446,"model_name":"logistic_regression"}
```

## Feature dictionary

| Feature | Description |
|---|---|
| `amount` | Transaction amount (USD) |
| `hour_of_day` | Hour of day the transaction occurred (0-24) |
| `merchant_category` | One of 12 categories (grocery, electronics, crypto_exchange, ...) |
| `distance_from_home_km` | Distance between transaction location and cardholder's home |
| `distance_from_last_txn_km` | Distance from the cardholder's previous transaction |
| `is_foreign_transaction` | 1 if transaction is outside the cardholder's home country |
| `is_online` | 1 if the transaction was made online |
| `card_present` | 1 if the physical card was used (0 for online/phone) |
| `txns_last_24h` | Number of transactions by this card in the last 24 hours |
| `account_age_days` | Age of the account in days |
| `cardholder_age` | Cardholder's age |
| `amount_to_avg_ratio` | This transaction's amount divided by the cardholder's typical spend |

## Notes / limitations (honest MVP scope)

- Synthetic data means the specific numeric metrics above describe how well
  the pipeline recovers the patterns *it itself* generated — they're a
  demonstration of correct methodology, not a claim about real-world fraud
  detection performance.
- No hyperparameter tuning (e.g. `GridSearchCV`) was done — models use
  reasonable defaults. That would be a natural next step.
- No gradient boosting library (XGBoost/LightGBM) is used to keep the
  dependency footprint small; Random Forest is used as the tree-based
  comparison instead. Swapping in `xgboost.XGBClassifier` is a drop-in
  change in `train.py`.
- The API loads the single latest trained model from `models/fraud_model.joblib`;
  there's no model registry/versioning, which a production system would need.
