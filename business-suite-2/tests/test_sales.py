from datetime import date, timedelta

import pytest

from sales.crm import Lead, leads_needing_followup, pipeline_summary
from sales.feedback_engine import Review, analyze_reviews, score_sentiment
from sales.loyalty import LoyaltyAccount, earn_points, record_referral, redeem_points
from sales.receivables_chaser import Invoice, chase_overdue_invoices


# --- crm ---

def test_pipeline_summary_groups_by_stage():
    leads = [Lead("A", stage="new", value=1000), Lead("B", stage="won", value=5000)]
    summary = pipeline_summary(leads)
    assert summary["new"]["count"] == 1
    assert summary["won"]["value"] == 5000


def test_leads_needing_followup_excludes_recent_and_closed():
    stale = Lead("Stale", stage="contacted", last_contacted=date.today() - timedelta(days=10))
    fresh = Lead("Fresh", stage="contacted", last_contacted=date.today())
    won = Lead("Won", stage="won", last_contacted=date.today() - timedelta(days=100))
    followups = leads_needing_followup([stale, fresh, won], stale_after_days=5)
    assert [l.name for l in followups] == ["Stale"]


# --- receivables_chaser ---

def test_chase_overdue_invoices_escalates_tone():
    invoices = [
        Invoice("INV1", "Client A", 1000, date.today() - timedelta(days=5)),
        Invoice("INV2", "Client B", 2000, date.today() - timedelta(days=40)),
    ]
    reminders = chase_overdue_invoices(invoices)
    tones = {r["invoice_no"]: r["tone"] for r in reminders}
    assert tones["INV1"] == "gentle"
    assert tones["INV2"] == "final"


def test_chase_overdue_invoices_ignores_not_yet_due():
    invoices = [Invoice("INV1", "Client A", 1000, date.today() + timedelta(days=5))]
    assert chase_overdue_invoices(invoices) == []


# --- feedback_engine ---

def test_score_sentiment_positive_and_negative():
    assert score_sentiment("Great service, love it, very helpful") > 0
    assert score_sentiment("Terrible, rude staff, disappointed") < 0


def test_analyze_reviews_flags_low_ratings():
    reviews = [Review("Alice", "Amazing experience", 5), Review("Bob", "Terrible, broken item", 1)]
    result = analyze_reviews(reviews)
    assert "Bob" in result["flagged_for_followup"]
    assert "Alice" not in result["flagged_for_followup"]


# --- loyalty ---

def test_earn_and_redeem_points():
    account = LoyaltyAccount("Alice")
    earned = earn_points(account, purchase_amount=1000, points_per_rupee=0.1)
    assert earned == 100
    value = redeem_points(account, 50)
    assert value == 25.0
    assert account.points == 50


def test_redeem_more_than_available_raises():
    account = LoyaltyAccount("Alice", points=10)
    with pytest.raises(ValueError):
        redeem_points(account, 20)


def test_tier_progression():
    account = LoyaltyAccount("Alice", points=2500)
    assert account.tier == "Gold"


def test_record_referral_adds_bonus_points():
    account = LoyaltyAccount("Alice", points=0)
    record_referral(account, "NewCustomer", bonus_points=100)
    assert account.points == 100
    assert "NewCustomer" in account.referrals
