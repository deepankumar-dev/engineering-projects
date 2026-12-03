import pytest

from inventory.forecasting import forecast_reorder


def test_stable_demand_reorder_point():
    demand = [10.0] * 30  # zero variance
    rec = forecast_reorder(demand, current_stock=50, lead_time_days=7, service_level=0.95)
    assert rec.avg_daily_demand == 10.0
    assert rec.safety_stock == 0.0  # no variance -> no safety stock needed
    assert rec.reorder_point == pytest.approx(70.0)  # 10 * 7


def test_stockout_risk_flagged_when_stock_below_reorder_point():
    demand = [10.0] * 30
    rec = forecast_reorder(demand, current_stock=50, lead_time_days=7, service_level=0.95)
    assert rec.stockout_risk is True  # 50 <= reorder point of 70


def test_higher_service_level_increases_safety_stock():
    demand = [10, 12, 8, 15, 5, 10, 11, 9, 14, 6]
    low = forecast_reorder(demand, current_stock=100, lead_time_days=7, service_level=0.90)
    high = forecast_reorder(demand, current_stock=100, lead_time_days=7, service_level=0.99)
    assert high.safety_stock > low.safety_stock
    assert high.reorder_point > low.reorder_point


def test_suggested_order_qty_targets_days_of_cover():
    demand = [10.0] * 30
    rec = forecast_reorder(demand, current_stock=0, lead_time_days=7, target_days_of_cover=30)
    assert rec.suggested_order_qty == pytest.approx(300.0)  # 30 days * 10/day, zero variance


def test_zero_demand_gives_infinite_days_of_stock():
    rec = forecast_reorder([0.0] * 10, current_stock=50, lead_time_days=5)
    assert rec.days_of_stock_left == float("inf")
