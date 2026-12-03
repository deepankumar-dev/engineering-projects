"""Reorder-point inventory forecasting from historical daily demand.

reorder_point = (avg_daily_demand * lead_time_days) + safety_stock
safety_stock  = z * demand_std_dev * sqrt(lead_time_days)

z comes from the target service level (e.g. 1.65 ~ 95%, 2.33 ~ 99%).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

SERVICE_LEVEL_Z = {0.90: 1.28, 0.95: 1.65, 0.975: 1.96, 0.99: 2.33}


@dataclass
class ReorderRecommendation:
    avg_daily_demand: float
    demand_std_dev: float
    safety_stock: float
    reorder_point: float
    days_of_stock_left: float
    suggested_order_qty: float
    stockout_risk: bool


def forecast_reorder(
    daily_demand: list[float],
    current_stock: float,
    lead_time_days: int,
    service_level: float = 0.95,
    target_days_of_cover: int = 30,
) -> ReorderRecommendation:
    if not daily_demand:
        raise ValueError("daily_demand history is empty")

    n = len(daily_demand)
    avg = sum(daily_demand) / n
    variance = sum((d - avg) ** 2 for d in daily_demand) / n
    std_dev = math.sqrt(variance)

    z = SERVICE_LEVEL_Z.get(service_level, 1.65)
    safety_stock = z * std_dev * math.sqrt(lead_time_days)
    reorder_point = avg * lead_time_days + safety_stock

    days_of_stock_left = current_stock / avg if avg > 0 else float("inf")
    target_stock = avg * target_days_of_cover + safety_stock
    suggested_order_qty = max(0.0, target_stock - current_stock)

    return ReorderRecommendation(
        avg_daily_demand=round(avg, 2),
        demand_std_dev=round(std_dev, 2),
        safety_stock=round(safety_stock, 2),
        reorder_point=round(reorder_point, 2),
        days_of_stock_left=round(days_of_stock_left, 1),
        suggested_order_qty=round(suggested_order_qty, 0),
        stockout_risk=current_stock <= reorder_point,
    )
