"""#49 Cash flow forecaster: projects runway from historical daily net cash
flow (bank/UPI export -> a list of daily net amounts is the expected input;
plug in a bank-statement/UPI-export parser upstream of this if you need one)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RunwayForecast:
    avg_daily_burn: float
    current_cash: float
    runway_days: float
    projected_zero_date_days_from_now: float | None


def forecast_runway(current_cash: float, daily_net_cash_flows: list[float]) -> RunwayForecast:
    if not daily_net_cash_flows:
        raise ValueError("daily_net_cash_flows is empty")
    avg_daily = sum(daily_net_cash_flows) / len(daily_net_cash_flows)
    if avg_daily >= 0:
        return RunwayForecast(avg_daily_burn=round(avg_daily, 2), current_cash=current_cash,
                               runway_days=float("inf"), projected_zero_date_days_from_now=None)
    runway_days = current_cash / abs(avg_daily)
    return RunwayForecast(avg_daily_burn=round(avg_daily, 2), current_cash=current_cash,
                           runway_days=round(runway_days, 1), projected_zero_date_days_from_now=round(runway_days, 1))


def project_balance(current_cash: float, daily_net_cash_flows: list[float], days_ahead: int) -> list[float]:
    avg_daily = sum(daily_net_cash_flows) / len(daily_net_cash_flows)
    balance = current_cash
    projection = []
    for _ in range(days_ahead):
        balance += avg_daily
        projection.append(round(balance, 2))
    return projection
