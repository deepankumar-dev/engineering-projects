"""Performance metrics computed from an equity curve."""
from __future__ import annotations

import numpy as np
import pandas as pd


def total_return(equity: pd.Series) -> float:
    return equity.iloc[-1] / equity.iloc[0] - 1.0


def cagr(equity: pd.Series, periods_per_year: int = 252) -> float:
    n_periods = len(equity) - 1
    if n_periods <= 0:
        return 0.0
    growth = equity.iloc[-1] / equity.iloc[0]
    years = n_periods / periods_per_year
    return growth ** (1 / years) - 1.0 if years > 0 else 0.0


def max_drawdown(equity: pd.Series) -> float:
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    return drawdown.min()


def sharpe_ratio(returns: pd.Series, risk_free: float = 0.0, periods_per_year: int = 252) -> float:
    excess = returns - risk_free / periods_per_year
    std = excess.std()
    if std == 0 or np.isnan(std):
        return 0.0
    return (excess.mean() / std) * np.sqrt(periods_per_year)


def summarize(equity: pd.Series, returns: pd.Series, periods_per_year: int = 252) -> dict:
    return {
        "total_return_pct": round(total_return(equity) * 100, 2),
        "cagr_pct": round(cagr(equity, periods_per_year) * 100, 2),
        "max_drawdown_pct": round(max_drawdown(equity) * 100, 2),
        "sharpe_ratio": round(sharpe_ratio(returns, periods_per_year=periods_per_year), 3),
    }
