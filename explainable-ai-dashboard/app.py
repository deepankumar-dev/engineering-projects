"""
Explainable AI Dashboard
========================
A Streamlit app that lets a non-expert understand WHY a trained
classification model made its predictions, using SHAP (SHapley Additive
exPlanations).

Ships with a demo: a RandomForestClassifier trained on a synthetic loan
approval dataset (data/loan_approval.csv, model/model.joblib).

Run:
    streamlit run app.py
"""

import json
import os

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
import streamlit as st

from explain_utils import get_class1_shap_values

MODEL_PATH = "model/model.joblib"
SPLIT_PATH = "model/train_test_split.joblib"
METRICS_PATH = "model/metrics.json"
DATA_PATH = "data/loan_approval.csv"

CATEGORY_LABELS = {
    "home_ownership": {0: "Rent", 1: "Mortgage", 2: "Own"},
    "employment_type": {0: "Unemployed", 1: "Part-time", 2: "Full-time", 3: "Self-employed"},
}

st.set_page_config(
    page_title="Explainable AI Dashboard",
    page_icon="🔍",
    layout="wide",
)

# --- fx3d: shared 3D/animation UI layer (injected into the parent Streamlit page) ---
def _fx3d_inject():
    import streamlit.components.v1 as components
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_shared3d")
    css = open(os.path.join(d, "fx3d.css"), encoding="utf-8").read()
    js = open(os.path.join(d, "fx3d.js"), encoding="utf-8").read()
    components.html(
        "<script>(function(){var p=window.parent,d=p.document;if(d.getElementById('fx3d-css'))return;"
        "var s=d.createElement('style');s.id='fx3d-css';s.textContent=%s;d.head.appendChild(s);"
        "var j=d.createElement('script');j.id='fx3d-js';j.textContent=%s;d.body.appendChild(j);})();</script>"
        % (json.dumps(css), json.dumps(js)), height=0)
try:
    _fx3d_inject()
except Exception:
    pass
# --- end fx3d ---


# ---------------------------------------------------------------------------
# Cached loaders
# ---------------------------------------------------------------------------
@st.cache_resource
def load_model():
    return joblib.load(MODEL_PATH)


@st.cache_resource
def load_split():
    return joblib.load(SPLIT_PATH)


@st.cache_data
def load_metrics():
    with open(METRICS_PATH) as f:
        return json.load(f)


@st.cache_resource
def build_explainer(_model):
    return shap.TreeExplainer(_model)


@st.cache_data
def compute_global_shap(_explainer, X_sample_key, X_sample):
    sv, ev = get_class1_shap_values(_explainer, X_sample)
    return sv, ev


def humanize(col: str) -> str:
    return col.replace("_", " ").title()


def format_row_for_display(row: pd.Series) -> pd.Series:
    display = row.astype(object)
    for col, mapping in CATEGORY_LABELS.items():
        if col in display.index:
            display[col] = mapping.get(int(display[col]), display[col])
    return display


# ---------------------------------------------------------------------------
# Guard: require trained artifacts
# ---------------------------------------------------------------------------
missing = [p for p in (MODEL_PATH, SPLIT_PATH, METRICS_PATH, DATA_PATH) if not os.path.exists(p)]
if missing:
    st.error(
        "Model artifacts not found. Please run the setup scripts first:\n\n"
        "```\npython make_dataset.py\npython train.py\n```\n\n"
        f"Missing: {missing}"
    )
    st.stop()

model = load_model()
split = load_split()
metrics = load_metrics()
explainer = build_explainer(model)

X_train, X_test = split["X_train"], split["X_test"]
y_train, y_test = split["y_train"], split["y_test"]
feature_cols = metrics["feature_cols"]

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Explainable AI Dashboard")
st.caption(
    "Understand *why* a machine learning model made a prediction — not just *what* it predicted. "
    "Powered by SHAP (SHapley Additive exPlanations)."
)

with st.expander("Why does explainability matter?", expanded=False):
    st.markdown(
        """
Machine learning models — especially ensembles like random forests or gradient boosted
trees — are often "black boxes": they produce accurate predictions but give no insight
into *why* a specific decision was made. This is a problem for:

- **Regulatory compliance** — laws such as the EU GDPR ("right to explanation"), the
  EU AI Act, and U.S. fair-lending regulations (ECOA / Regulation B) require that
  consequential automated decisions (loans, hiring, insurance) can be explained to the
  people they affect.
- **Trust and adoption** — domain experts (loan officers, doctors, underwriters) are far
  more likely to trust and correctly override a model when they can see the reasoning
  behind a specific prediction.
- **Debugging and fairness audits** — global feature importance can reveal that a model
  is relying on a proxy for a protected attribute, or on a feature that shouldn't
  matter, long before it causes real-world harm.

**SHAP** assigns every feature a signed contribution value for a given prediction,
based on cooperative game theory (Shapley values). Contributions sum exactly to
`prediction - baseline`, which makes the explanation both intuitive and mathematically
consistent — a rarity in the XAI space.
        """
    )

st.divider()

# ---------------------------------------------------------------------------
# Model performance
# ---------------------------------------------------------------------------
st.header("1. Model Performance")
col1, col2, col3, col4 = st.columns(4)
col1.metric("Accuracy", f"{metrics['accuracy']:.1%}")
col2.metric("ROC-AUC", f"{metrics['roc_auc']:.3f}")
col3.metric("Train rows", metrics["n_train"])
col4.metric("Test rows", metrics["n_test"])

with st.expander("Full classification report"):
    report_df = pd.DataFrame(metrics["classification_report"]).T
    st.dataframe(report_df.style.format("{:.3f}"), width="stretch")

st.caption(
    "Model: RandomForestClassifier (scikit-learn) trained on a synthetic loan-approval "
    "dataset with realistic, correlated features. See `train.py`."
)

st.divider()

# ---------------------------------------------------------------------------
# Global explanation
# ---------------------------------------------------------------------------
st.header("2. Global Explanation — What does the model care about overall?")
st.write(
    "The SHAP summary plot below shows, across a sample of test-set rows, which features "
    "push predictions toward **approval** (positive SHAP value, red = high feature value) "
    "or toward **denial** (negative SHAP value)."
)

sample_size = st.slider(
    "Number of test rows to use for the global explanation",
    min_value=50,
    max_value=min(500, len(X_test)),
    value=min(200, len(X_test)),
    step=50,
)
X_global_sample = X_test.iloc[:sample_size]

with st.spinner("Computing SHAP values..."):
    global_sv, global_ev = compute_global_shap(explainer, sample_size, X_global_sample)

col_a, col_b = st.columns([3, 2])

with col_a:
    st.subheader("Feature importance (SHAP summary / beeswarm)")
    fig, ax = plt.subplots(figsize=(8, 6))
    shap.summary_plot(
        global_sv, X_global_sample, show=False, plot_size=None
    )
    st.pyplot(fig, clear_figure=True)

with col_b:
    st.subheader("Mean |SHAP value| ranking")
    mean_abs = np.abs(global_sv).mean(axis=0)
    importance_df = (
        pd.DataFrame({"feature": feature_cols, "mean_abs_shap": mean_abs})
        .sort_values("mean_abs_shap", ascending=False)
        .reset_index(drop=True)
    )
    importance_df["feature"] = importance_df["feature"].apply(humanize)
    st.bar_chart(importance_df.set_index("feature"), width="stretch")
    st.dataframe(importance_df, width="stretch", hide_index=True)

st.divider()

# ---------------------------------------------------------------------------
# Local explanation
# ---------------------------------------------------------------------------
st.header("3. Local Explanation — Why this one prediction?")
st.write(
    "Pick a row from the test set (or edit the feature values manually) to see the "
    "model's prediction and exactly which features pushed it up or down."
)

mode = st.radio(
    "Select input method",
    ["Pick a sample row from the test set", "Enter custom feature values"],
    horizontal=True,
)

if mode == "Pick a sample row from the test set":
    row_idx = st.selectbox(
        "Row index (test set)",
        options=list(range(len(X_test))),
        format_func=lambda i: f"Row {i} — actual outcome: {'Approved' if y_test.iloc[i] == 1 else 'Denied'}",
    )
    input_row = X_test.iloc[[row_idx]]
    st.caption("You can also inspect the raw feature values below.")
    st.dataframe(format_row_for_display(input_row.iloc[0]).astype(str).to_frame("value"), width="stretch")
else:
    st.write("Enter values for a hypothetical applicant:")
    default_row = X_train.iloc[0]
    cols = st.columns(3)
    values = {}
    for i, col in enumerate(feature_cols):
        target_col = cols[i % 3]
        if col in CATEGORY_LABELS:
            mapping = CATEGORY_LABELS[col]
            inv_mapping = {v: k for k, v in mapping.items()}
            label = target_col.selectbox(
                humanize(col), options=list(mapping.values()), key=f"input_{col}"
            )
            values[col] = inv_mapping[label]
        else:
            col_min = float(X_train[col].min())
            col_max = float(X_train[col].max())
            col_default = float(default_row[col])
            values[col] = target_col.number_input(
                humanize(col),
                min_value=col_min,
                max_value=col_max * 1.5,
                value=col_default,
                key=f"input_{col}",
            )
    input_row = pd.DataFrame([values])[feature_cols]

# --- Prediction ---
pred_class = model.predict(input_row)[0]
pred_proba = model.predict_proba(input_row)[0]

pred_label = "Approved" if pred_class == 1 else "Denied"
pred_color = "green" if pred_class == 1 else "red"

st.subheader("Prediction")
c1, c2 = st.columns([1, 2])
with c1:
    st.markdown(f"### :{pred_color}[{pred_label}]")
    st.metric("P(approved)", f"{pred_proba[1]:.1%}")
with c2:
    st.progress(float(pred_proba[1]))
    st.caption(
        f"The model predicts **{pred_label}** with {pred_proba[1]:.1%} probability of approval "
        f"(baseline / average approval rate in the explainer's background sample: {global_ev:.1%})."
    )

# --- Local SHAP explanation ---
st.subheader("Which features drove this specific prediction?")

local_sv, local_ev = get_class1_shap_values(explainer, input_row)
local_sv_row = local_sv[0]

explanation = shap.Explanation(
    values=local_sv_row,
    base_values=local_ev,
    data=input_row.iloc[0].values,
    feature_names=[humanize(c) for c in feature_cols],
)

plot_type = st.radio(
    "Plot type", ["Waterfall", "Bar (SHAP contribution)"], horizontal=True
)

fig2, ax2 = plt.subplots(figsize=(9, 5))
if plot_type == "Waterfall":
    shap.plots.waterfall(explanation, show=False, max_display=len(feature_cols))
else:
    shap.plots.bar(explanation, show=False, max_display=len(feature_cols))
st.pyplot(fig2, clear_figure=True)

st.caption(
    "Positive (red) bars push the prediction toward **Approved**; negative (blue) bars push "
    "toward **Denied**. The values start from the model's baseline (average prediction over the "
    "background sample) and sum exactly to the final predicted value — this is the key "
    "mathematical guarantee that makes SHAP explanations trustworthy."
)

with st.expander("Raw SHAP contribution table"):
    contrib_df = pd.DataFrame(
        {
            "feature": [humanize(c) for c in feature_cols],
            "value": input_row.iloc[0].values,
            "shap_contribution": local_sv_row,
        }
    ).sort_values("shap_contribution", key=np.abs, ascending=False)
    st.dataframe(contrib_df, width="stretch", hide_index=True)

st.divider()
st.caption(
    "Built as a resume/demo project. See README.md for setup and architecture notes."
)
