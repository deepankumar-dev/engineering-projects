from datetime import date, datetime, timedelta

import pytest

from ops.business_health import HealthInputs, compute_health_score
from ops.cash_flow_forecaster import forecast_runway, project_balance
from ops.compliance_tracker import Contract, overdue_contracts, upcoming_expirations
from ops.document_automation import generate_agreement, generate_quote
from ops.expense_ocr import categorize_expense, extract_amount
from ops.franchise_management import LocationPerformance, compare_locations
from ops.order_aggregator import ChannelOrder, aggregate_orders, revenue_by_channel
from ops.payroll import compute_esi, compute_pf, generate_payslip
from ops.pos_system import OfflineFirstPOS
from ops.pricing_optimizer import optimize_price
from ops.restaurant_management import (OrderItem, TableSession, average_table_turn,
                                        deplete_inventory, waste_report)
from ops.scheduling import Appointment, has_conflict, verify_geofenced_checkin
from ops.shipping_comparison import CourierRate, cheapest_courier, compare_all, fastest_courier
from ops.vendor_management import QuoteRecord, best_current_vendor, flag_price_increases
from ops.whatsapp_automation import WhatsAppOrder


# --- cash_flow_forecaster ---

def test_forecast_runway_negative_burn():
    result = forecast_runway(current_cash=100_000, daily_net_cash_flows=[-1000] * 10)
    assert result.runway_days == pytest.approx(100)


def test_forecast_runway_positive_cash_flow_is_infinite():
    result = forecast_runway(current_cash=100_000, daily_net_cash_flows=[500] * 10)
    assert result.runway_days == float("inf")


def test_project_balance_declines_with_burn():
    projection = project_balance(10_000, [-100] * 5, days_ahead=3)
    assert projection == [9900.0, 9800.0, 9700.0]


# --- vendor_management ---

def test_best_current_vendor_picks_cheapest_latest_quote():
    quotes = [
        QuoteRecord("VendorA", "Steel", 100, date(2024, 1, 1)),
        QuoteRecord("VendorB", "Steel", 90, date(2024, 1, 5)),
    ]
    best = best_current_vendor(quotes, "Steel")
    assert best.vendor == "VendorB"


def test_flag_price_increases():
    quotes = [
        QuoteRecord("VendorA", "Steel", 100, date(2024, 1, 1)),
        QuoteRecord("VendorA", "Steel", 120, date(2024, 2, 1)),
    ]
    flags = flag_price_increases(quotes, threshold_pct=10)
    assert len(flags) == 1
    assert flags[0]["change_pct"] == 20.0


# --- pos_system ---

def test_pos_sync_is_idempotent():
    pos = OfflineFirstPOS()
    pos.record_sale("Widget", 2, 50.0)
    remote = []
    pushed_first = pos.sync(remote)
    pushed_second = pos.sync(remote)
    assert pushed_first == 1
    assert pushed_second == 0
    assert len(remote) == 1


def test_pos_daily_total():
    pos = OfflineFirstPOS()
    pos.record_sale("A", 1, 100)
    pos.record_sale("B", 2, 50)
    assert pos.daily_total() == 200


# --- restaurant_management ---

def test_average_table_turn_ignores_open_sessions():
    now = datetime(2024, 1, 1, 12, 0)
    sessions = [
        TableSession(1, now, cleared_at=now + timedelta(minutes=45)),
        TableSession(2, now, cleared_at=None),
    ]
    assert average_table_turn(sessions) == 45.0


def test_deplete_inventory_uses_recipe():
    inventory = {"flour": 10.0}
    recipe = {"bread": {"flour": 0.5}}
    orders = [OrderItem("bread", 4)]
    updated = deplete_inventory(inventory, recipe, orders)
    assert updated["flour"] == 8.0


def test_waste_report_detects_gap():
    waste = waste_report({"flour": 10}, {"flour": 5}, sold_consumption={"flour": 3})
    assert waste["flour"] == 2  # used 5, expected 3 -> 2 wasted


# --- scheduling ---

def test_has_conflict_detects_overlap():
    base = datetime(2024, 1, 1, 10, 0)
    existing = [Appointment("Alice", "Haircut", base, 30)]
    overlapping = Appointment("Bob", "Haircut", base + timedelta(minutes=15), 30)
    non_overlapping = Appointment("Carol", "Haircut", base + timedelta(minutes=30), 30)
    assert has_conflict(existing, overlapping) is True
    assert has_conflict(existing, non_overlapping) is False


def test_geofence_checkin_within_radius():
    result = verify_geofenced_checkin(12.9716, 77.5946, 12.9716, 77.5946, radius_meters=150)
    assert result["within_geofence"] is True


def test_geofence_checkin_outside_radius():
    result = verify_geofenced_checkin(12.9716, 77.5946, 13.0827, 80.2707, radius_meters=150)
    assert result["within_geofence"] is False


# --- payroll ---

def test_compute_pf_capped_at_wage_ceiling():
    assert compute_pf(30_000) == pytest.approx(15_000 * 0.12)


def test_compute_esi_zero_above_ceiling():
    assert compute_esi(25_000) == 0.0
    assert compute_esi(15_000) == pytest.approx(15_000 * 0.0075)


def test_generate_payslip_net_less_than_gross():
    slip = generate_payslip("Alice", basic=30_000, hra=12_000, other_allowances=3_000, annual_ctc_for_tds=600_000)
    assert slip.net_pay < slip.gross


# --- whatsapp_automation ---

def test_order_transition_valid_path():
    order = WhatsAppOrder("ORD1", "+911234567890")
    order.transition("confirmed")
    order.transition("packed")
    order.transition("shipped")
    assert order.status == "shipped"


def test_order_transition_invalid_raises():
    order = WhatsAppOrder("ORD1", "+911234567890")
    with pytest.raises(ValueError):
        order.transition("delivered")  # can't skip straight from placed to delivered


# --- pricing_optimizer ---

def test_optimize_price_respects_min_margin():
    rec = optimize_price(cost=50, reference_price=100, reference_demand=1000, elasticity=-1.5,
                          competitor_prices=[95, 105], min_margin_pct=20)
    assert rec.recommended_price >= rec.min_viable_price


# --- expense_ocr ---

def test_extract_amount_from_receipt_text():
    text = "Cafe Coffee Day\nItem: Latte\nTotal: Rs 250.00\nThank you!"
    assert extract_amount(text) == 250.00


def test_categorize_expense_food():
    assert categorize_expense("Swiggy order for dinner") == "Food"


def test_categorize_expense_uncategorized():
    assert categorize_expense("random unrelated text") == "Uncategorized"


# --- business_health ---

def test_compute_health_score_healthy_business():
    x = HealthInputs(revenue_growth_pct=20, gross_margin_pct=50, cash_runway_months=18, monthly_churn_pct=1)
    result = compute_health_score(x)
    assert result["rating"] == "healthy"


def test_compute_health_score_at_risk_business():
    x = HealthInputs(revenue_growth_pct=-30, gross_margin_pct=5, cash_runway_months=1, monthly_churn_pct=10)
    result = compute_health_score(x)
    assert result["rating"] == "at risk"


# --- franchise_management ---

def test_compare_locations_flags_underperformers():
    locations = [
        LocationPerformance("Store A", monthly_revenue=100_000, monthly_costs=60_000),  # 40% margin
        LocationPerformance("Store B", monthly_revenue=100_000, monthly_costs=95_000),  # 5% margin
    ]
    result = compare_locations(locations)
    assert "Store B" in result["underperformers"]


# --- compliance_tracker ---

def test_upcoming_expirations_and_overdue():
    contracts = [
        Contract("Lease", "Landlord", date.today() + timedelta(days=10)),
        Contract("Auto-renew", "Vendor", date.today() + timedelta(days=5), auto_renews=True),
        Contract("Expired", "OldVendor", date.today() - timedelta(days=2)),
    ]
    upcoming = upcoming_expirations(contracts, within_days=30)
    overdue = overdue_contracts(contracts)
    assert [c.name for c in upcoming] == ["Lease"]
    assert [c.name for c in overdue] == ["Expired"]


# --- document_automation ---

def test_generate_quote_totals_line_items():
    quote = generate_quote("Acme Corp", [("Item A", 100.0), ("Item B", 200.0)])
    assert "Rs 300.00" in quote
    assert "Acme Corp" in quote


def test_generate_agreement_includes_parties():
    agreement = generate_agreement("MyCo", "ClientCo", scope="Web development", fee=50000)
    assert "MyCo" in agreement and "ClientCo" in agreement


# --- order_aggregator ---

def test_aggregate_orders_merges_channels():
    amazon = lambda: [ChannelOrder("amazon", "A1", "Alice", 500, "shipped")]
    flipkart = lambda: [ChannelOrder("flipkart", "F1", "Bob", 300, "placed")]
    orders = aggregate_orders(amazon, flipkart)
    assert len(orders) == 2
    revenue = revenue_by_channel(orders)
    assert revenue == {"amazon": 500.0, "flipkart": 300.0}


# --- shipping_comparison ---

def test_cheapest_and_fastest_courier():
    rates = [
        CourierRate("Delhivery", weight_slab_kg=5, rate_per_slab=100, estimated_days=3),
        CourierRate("Bluedart", weight_slab_kg=5, rate_per_slab=150, estimated_days=1),
    ]
    assert cheapest_courier(rates, 2).courier == "Delhivery"
    assert fastest_courier(rates, 2).courier == "Bluedart"


def test_compare_all_excludes_ineligible_weight_slabs():
    rates = [CourierRate("SmallCourier", weight_slab_kg=2, rate_per_slab=50, estimated_days=2)]
    result = compare_all(rates, weight_kg=5)
    assert result == []
