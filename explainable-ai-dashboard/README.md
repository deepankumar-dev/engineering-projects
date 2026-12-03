# Explainable AI Dashboard

A Streamlit dashboard that takes a trained tabular classification model and explains its
predictions using **SHAP** (SHapley Additive exPlanations) — both globally (what does the
model care about overall?) and locally (why did it make *this* specific prediction?).

Ships with a complete working demo: a `RandomForestClassifier` trained on a synthetic
**loan approval** dataset, so you can `streamlit run app.py` and start clicking around
immediately with no setup beyond installing dependencies.

## Why explainability matters

Machine learning models — especially ensembles like random forests or gradient boosted
trees — are often "black boxes": accurate, but opaque about *why* they made a specific
decision. This matters for:

- **Regulatory compliance** — GDPR's "right to explanation," the EU AI Act, and U.S.
  fair-lending rules (ECOA / Regulation B) require that consequential automated
  decisions (loans, hiring, insurance, credit) be explainable to the people they affect.
- **Trust and adoption** — domain experts (loan officers, doctors, underwriters) trust
  and correctly override a model far more often when they can see its reasoning.
- **Debugging and fairness audits** — global feature importance can surface a model
  leaning on a proxy for a protected attribute, or on a feature that shouldn't matter,
  before it causes real-world harm.

SHAP assigns every feature a signed contribution to a prediction, grounded in
cooperative game theory (Shapley values). Contributions sum exactly to
`prediction - baseline`, which is what makes SHAP explanations both intuitive *and*
mathematically consistent.

## What it does

1. **Global explanation** — a SHAP summary (beeswarm) plot and a mean-|SHAP| bar chart
   showing which features drive the model's predictions across the whole test set, and
   in which direction.
2. **Local explanation** — pick any row from the test set (or type in custom applicant
   values), see the model's prediction and probability, and a SHAP waterfall/bar plot
   showing exactly which features pushed that one prediction up or down, and by how
   much.
3. **Model performance** — accuracy, ROC-AUC, and a full classification report, so the
   explanations are viewed with the model's actual reliability in mind.

## Project structure

```
explainable-ai-dashboard/
├── app.py               # Streamlit dashboard (run this)
├── train.py              # Trains the model, saves model + metrics + split
├── make_dataset.py       # Generates the synthetic loan-approval CSV
├── explain_utils.py      # SHAP helper functions (version-robust)
├── data/
│   └── loan_approval.csv # Generated demo dataset (3,000 rows)
├── model/
│   ├── model.joblib             # Trained RandomForestClassifier
│   ├── train_test_split.joblib  # Saved train/test split (for the dashboard)
│   └── metrics.json             # Accuracy / ROC-AUC / classification report
└── requirements.txt
```

## The demo dataset

`make_dataset.py` generates a **synthetic loan approval** dataset (3,000 rows) with
realistic, *correlated* features and a target driven by a hand-crafted scoring function
(not random noise), so the SHAP explanations are genuinely meaningful:

| Feature | Description |
|---|---|
| `age` | Applicant age |
| `income` | Annual income (loosely correlated with age) |
| `credit_score` | 300–850, correlated with income & age |
| `years_employed` | Years at current job |
| `loan_amount` | Amount requested |
| `existing_debt` | Current outstanding debt |
| `debt_to_income` | Derived: `existing_debt / income` |
| `num_dependents` | Number of dependents |
| `home_ownership` | 0=Rent, 1=Mortgage, 2=Own |
| `employment_type` | 0=Unemployed, 1=Part-time, 2=Full-time, 3=Self-employed |
| `num_defaults` | Number of prior loan defaults |
| `loan_approved` (target) | 0=Denied, 1=Approved |

Higher income/credit score/years employed and lower debt-to-income and defaults
increase approval odds — mirroring how a real underwriting model would behave, which is
what makes the SHAP plots read as sensible rather than arbitrary.

## Setup

```bash
# 1. Create a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

# 2. Install dependencies
pip install -r requirements.txt
```

## Train the model

The repo already ships with a generated dataset and a trained model under `data/` and
`model/`, so you can skip straight to launching the dashboard. To regenerate everything
from scratch (e.g. after changing `make_dataset.py` or `train.py`):

```bash
python make_dataset.py   # regenerates data/loan_approval.csv
python train.py          # trains the model, writes model/*.joblib and model/metrics.json
```

`train.py` prints held-out accuracy and ROC-AUC when it finishes.

## Launch the dashboard

```bash
streamlit run app.py
```

Then open the URL Streamlit prints (default `http://localhost:8501`). Use the
**"Pick a sample row from the test set"** control to explore local explanations for
real rows, or switch to **"Enter custom feature values"** to build a hypothetical
applicant and see the model's SHAP-explained prediction update live.

## Verifying it works (what was actually tested)

- `python make_dataset.py` and `python train.py` run end-to-end and produce a model
  with ~82% accuracy / ~0.89 ROC-AUC on held-out data.
- A standalone script (no Streamlit) loads the trained model, builds a
  `shap.TreeExplainer`, computes SHAP values for both a batch (global) and a single row
  (local), and renders the summary, waterfall, and bar plots — confirming the SHAP
  computation and plotting code paths are correct independent of the UI.
- The Streamlit server was started in the background (`streamlit run app.py --server.headless true`)
  and confirmed serving via HTTP 200 responses on `/` and the `/_stcore/health` endpoint,
  with no errors or tracebacks in the server log.

## Using your own CSV + model

The code is organized so swapping in a different dataset mostly works:

1. Replace `data/loan_approval.csv` with your CSV (or point `DATA_PATH` in `train.py`
   at it).
2. Update `TARGET_COL` and `CATEGORICAL_COLS` in `train.py` to match your columns.
3. Re-run `python train.py`.
4. In `app.py`, update `CATEGORY_LABELS` if you want human-readable labels for
   categorical/encoded columns in the local-explanation view (optional — the dashboard
   works fine without it).

This works out of the box for any scikit-learn tree-based classifier
(`RandomForestClassifier`, `GradientBoostingClassifier`, `ExtraTreesClassifier`, XGBoost,
LightGBM) since `shap.TreeExplainer` supports them directly. For other model types
(linear models, SVMs, neural nets) swap `shap.TreeExplainer` for `shap.Explainer` /
`shap.KernelExplainer` in `app.py` and `explain_utils.py`.

## Tech stack

- **scikit-learn** — model training (`RandomForestClassifier`)
- **SHAP** — model explainability (global + local)
- **Streamlit** — interactive dashboard UI
- **pandas / numpy** — data generation and manipulation
- **matplotlib** — SHAP plot rendering inside Streamlit

## License

MIT — free to use, adapt, and extend.
