"""
app.py
------
Small demo FastAPI service that loads the trained fraud-detection model and
exposes a /predict endpoint for scoring new transactions in real time.

Run:
    uvicorn app:app --reload --port 8000

Then:
    curl -X POST http://127.0.0.1:8000/predict -H "Content-Type: application/json" -d '{...}'
"""

import os
from typing import Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

MODEL_PATH = "models/fraud_model.joblib"

app = FastAPI(
    title="Fraud Detection Demo API",
    description="Scores credit card transactions for fraud probability using "
                 "a model trained on a synthetic, imbalance-aware pipeline.",
    version="1.0.0",
)

_artifact = None


def get_artifact():
    global _artifact
    if _artifact is None:
        if not os.path.exists(MODEL_PATH):
            raise HTTPException(
                status_code=503,
                detail=f"Model not found at {MODEL_PATH}. Run `python train.py` first.",
            )
        _artifact = joblib.load(MODEL_PATH)
    return _artifact


class Transaction(BaseModel):
    amount: float = Field(..., gt=0, description="Transaction amount in USD")
    hour_of_day: float = Field(..., ge=0, le=24, description="Hour of day (0-24)")
    merchant_category: Literal[
        "grocery", "restaurant", "gas_station", "online_retail", "electronics",
        "travel", "entertainment", "utilities", "pharmacy", "jewelry",
        "cash_advance", "crypto_exchange",
    ]
    distance_from_home_km: float = Field(..., ge=0)
    distance_from_last_txn_km: float = Field(..., ge=0)
    is_foreign_transaction: int = Field(..., ge=0, le=1)
    is_online: int = Field(..., ge=0, le=1)
    card_present: int = Field(..., ge=0, le=1)
    txns_last_24h: int = Field(..., ge=0)
    account_age_days: int = Field(..., ge=0)
    cardholder_age: int = Field(..., ge=18, le=110)
    amount_to_avg_ratio: float = Field(..., ge=0, description="Amount / cardholder's typical spend")

    class Config:
        json_schema_extra = {
            "example": {
                "amount": 1450.00,
                "hour_of_day": 3.5,
                "merchant_category": "electronics",
                "distance_from_home_km": 320.0,
                "distance_from_last_txn_km": 280.0,
                "is_foreign_transaction": 1,
                "is_online": 1,
                "card_present": 0,
                "txns_last_24h": 9,
                "account_age_days": 45,
                "cardholder_age": 34,
                "amount_to_avg_ratio": 6.2,
            }
        }


class PredictionResponse(BaseModel):
    fraud_probability: float
    is_flagged: bool
    threshold_used: float
    model_name: str


@app.get("/")
def root():
    return {
        "service": "fraud-detection-ml demo API",
        "endpoints": ["/predict (POST)", "/health (GET)", "/docs"],
    }


@app.get("/health")
def health():
    artifact = get_artifact()
    return {
        "status": "ok",
        "model_name": artifact["model_name"],
        "threshold": artifact["threshold"],
    }


@app.post("/predict", response_model=PredictionResponse)
def predict(txn: Transaction):
    artifact = get_artifact()
    preprocessor = artifact["preprocessor"]
    model = artifact["model"]
    threshold = artifact["threshold"]

    row = pd.DataFrame([txn.model_dump()])
    row = row[artifact["numeric_features"] + artifact["categorical_features"]]

    X = preprocessor.transform(row)
    proba = float(model.predict_proba(X)[:, 1][0])
    flagged = proba >= threshold

    return PredictionResponse(
        fraud_probability=round(proba, 6),
        is_flagged=bool(flagged),
        threshold_used=threshold,
        model_name=artifact["model_name"],
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)

# --- fx3d: shared 3D/animation UI layer ---
def _fx3d_load():
    import sys, os
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        p = os.path.join(d, "_shared3d")
        if os.path.isdir(p):
            sys.path.insert(0, p)
            import fx3d
            return fx3d
        d = os.path.dirname(d)
try:
    _fx = _fx3d_load()
    _fx.install_asgi(app)
except Exception:
    pass
# --- end fx3d ---
