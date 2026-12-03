import json
import os

import pytest

from research.dcf import discount_cash_flows, project_fcf, run_dcf, terminal_value
from research.earnings_call import analyze_transcript
from research.management_scorer import ManagementInputs, score_management
from research.moat_analysis import score_moat
from research.ownership_tracker import (InsiderTransaction, ShareholdingSnapshot,
                                         detect_shareholding_trend, summarize_insider_activity)
from research.red_flags import AltmanInputs, altman_z_score
from research.supply_chain import SupplyChainMap, SupplyChainNode
from research.thesis_journal import ThesisEntry, ThesisJournal, detect_bias
from research.watchlist_pipeline import run_and_diff
from datetime import date, timedelta


# --- dcf ---

def test_project_fcf_compounds_growth():
    fcfs = project_fcf(100, growth_rate_pct=10, years=3)
    assert fcfs == [110.0, 121.0, 133.1]


def test_terminal_value_requires_discount_above_growth():
    with pytest.raises(ValueError):
        terminal_value(100, discount_rate_pct=5, terminal_growth_pct=6)


def test_run_dcf_produces_positive_equity_value():
    result = run_dcf(base_fcf=100, growth_rate_pct=8, years=5, discount_rate_pct=12,
                      terminal_growth_pct=4, net_debt=50, shares_outstanding=100)
    assert result.equity_value > 0
    assert result.value_per_share == pytest.approx(result.equity_value / 100, abs=0.01)


# --- earnings_call ---

def test_analyze_transcript_detects_positive_sentiment():
    text = "We delivered strong growth and record revenue with robust momentum across segments."
    result = analyze_transcript(text)
    assert result.sentiment_score > 0


def test_analyze_transcript_flags_hedging_language():
    text = "We believe demand will improve, although we cannot guarantee this outcome. It is possible that trends shift."
    result = analyze_transcript(text)
    assert len(result.hedging_sentences) >= 2


# --- management_scorer ---

def test_score_management_rewards_consistent_high_roce():
    x = ManagementInputs(roce_history_pct=[25, 26, 24, 25, 27], capital_allocation_score=8,
                          promoter_pledge_pct=0, exec_pay_pct_of_profit=1.5)
    result = score_management(x)
    assert result["rating"] == "strong"


def test_score_management_penalizes_pledged_shares():
    good = ManagementInputs([20]*5, 7, promoter_pledge_pct=0, exec_pay_pct_of_profit=1)
    bad = ManagementInputs([20]*5, 7, promoter_pledge_pct=40, exec_pay_pct_of_profit=1)
    assert score_management(good)["overall_score"] > score_management(bad)["overall_score"]


# --- moat_analysis ---

def test_score_moat_detects_multiple_categories():
    text = "Our strong brand loyalty and network effect create a wide moat, backed by key patents."
    result = score_moat(text)
    assert "brand" in result.categories_present
    assert "network_effects" in result.categories_present
    assert result.moat_strength in {"narrow", "wide"}


def test_score_moat_none_when_no_keywords():
    result = score_moat("The company sells widgets and had a normal quarter.")
    assert result.moat_strength == "none"


# --- ownership_tracker ---

def test_summarize_insider_activity_net_accumulation():
    txns = [
        InsiderTransaction("2024-01-01", "CEO", "BUY", 1000),
        InsiderTransaction("2024-01-05", "CFO", "SELL", 200),
    ]
    result = summarize_insider_activity(txns)
    assert result["net_quantity"] == 800
    assert result["signal"] == "net accumulation"


def test_detect_shareholding_trend_flags_fii_accumulation():
    snapshots = [
        ShareholdingSnapshot("Q1", promoter_pct=50, fii_pct=10, dii_pct=15, public_pct=25),
        ShareholdingSnapshot("Q2", promoter_pct=50, fii_pct=13, dii_pct=15, public_pct=22),
    ]
    result = detect_shareholding_trend(snapshots)
    assert "FII accumulation" in result["flags"]


# --- red_flags ---

def test_altman_z_score_zones():
    safe = AltmanInputs(working_capital=50, retained_earnings=100, ebit=80,
                         market_value_equity=500, sales=300, total_assets=400, total_liabilities=100)
    result = altman_z_score(safe)
    assert result["zone"] == "safe"


def test_altman_z_score_distress_zone():
    distressed = AltmanInputs(working_capital=-20, retained_earnings=-50, ebit=-10,
                               market_value_equity=20, sales=100, total_assets=400, total_liabilities=380)
    result = altman_z_score(distressed)
    assert result["zone"] == "distress"


# --- supply_chain ---

def test_concentration_risk_flags_dependent_nodes():
    scm = SupplyChainMap("Acme", nodes=[
        SupplyChainNode("BigCustomer", "customer", revenue_dependency_pct=35),
        SupplyChainNode("SmallCustomer", "customer", revenue_dependency_pct=5),
    ])
    risky = scm.concentration_risk(threshold_pct=20)
    assert len(risky) == 1
    assert risky[0].name == "BigCustomer"


# --- thesis_journal ---

def test_thesis_entry_due_for_review():
    old_entry = ThesisEntry("TCS", (date.today() - timedelta(days=100)).isoformat(), "cheap valuation", review_interval_days=90)
    fresh_entry = ThesisEntry("TCS", date.today().isoformat(), "cheap valuation", review_interval_days=90)
    assert old_entry.is_due_for_review() is True
    assert fresh_entry.is_due_for_review() is False


def test_thesis_journal_persists_and_reloads(tmp_path):
    path = str(tmp_path / "journal.json")
    journal = ThesisJournal(path)
    journal.log(ThesisEntry("TCS", date.today().isoformat(), "growth thesis"))
    reloaded = ThesisJournal(path)
    assert len(reloaded.entries) == 1
    assert reloaded.entries[0].symbol == "TCS"


def test_detect_bias_flags_overconfidence():
    result = detect_bias("This stock is a sure thing and definitely will double, no risk at all.")
    assert not result["clean"]
    assert len(result["overconfidence_flags"]) >= 2


def test_detect_bias_clean_text():
    result = detect_bias("Valuation looks reasonable given growth prospects, though competition is a risk.")
    assert result["clean"] is True


# --- watchlist_pipeline ---

def test_run_and_diff_detects_added_and_removed(tmp_path):
    path = str(tmp_path / "history.json")
    run_and_diff(lambda: ["A", "B", "C"], history_path=path)
    result = run_and_diff(lambda: ["B", "C", "D"], history_path=path)
    assert result["added"] == ["D"]
    assert result["removed"] == ["A"]
