from datetime import date, datetime, timedelta

import pytest

from core.accountability import Partnership
from core.breathing import generate_session, recommend_pattern, session_duration_seconds
from core.daily_reflection import ReflectionJournal
from core.digital_wellbeing import analyze_usage
from core.focus_timer import FocusSession, weekly_report
from core.future_letter import FutureLetterBox
from core.goals import check_in, current_week_number, decompose_goal, progress_summary
from core.habits import Habit, WinLog
from core.life_dashboard import LifeDomainScore, weekly_review
from core.mood_tracker import DayLog, correlate_factors, strongest_influence
from core.reframe import detect_distortions, reframe
from core.values import ValueProfile, generate_affirmations, score_decision_against_values


# --- daily_reflection ---

def test_wind_down_sets_reflection_and_plan():
    journal = ReflectionJournal()
    entry = journal.wind_down("Good day overall", "Start with the report")
    assert entry.evening_reflection == "Good day overall"
    assert entry.tomorrow_plan == "Start with the report"


def test_gratitude_streak_breaks_on_gap():
    journal = ReflectionJournal()
    today = date(2024, 6, 10)
    journal.log_gratitude(["health"], day=today)
    journal.log_gratitude(["family"], day=today - timedelta(days=1))
    # gap at day-2
    journal.log_gratitude(["work"], day=today - timedelta(days=3))
    assert journal.gratitude_streak(today=today) == 2


# --- mood_tracker ---

def test_correlate_factors_detects_sleep_link():
    logs = [
        DayLog(mood_score=3, sleep_hours=4, exercise_minutes=0, screen_time_hours=8, work_hours=9),
        DayLog(mood_score=8, sleep_hours=8, exercise_minutes=30, screen_time_hours=2, work_hours=6),
        DayLog(mood_score=5, sleep_hours=6, exercise_minutes=15, screen_time_hours=4, work_hours=7),
    ]
    correlations = correlate_factors(logs)
    assert correlations["sleep_hours"] > 0.5


def test_strongest_influence_returns_a_factor():
    logs = [DayLog(3, 4, 0, 8, 9), DayLog(8, 8, 30, 2, 6)]
    assert strongest_influence(logs) in {"sleep_hours", "exercise_minutes", "screen_time_hours", "work_hours"}


# --- habits ---

def test_habit_streak_counts_consecutive_days():
    habit = Habit("Exercise", "I am someone who exercises daily")
    today = date(2024, 6, 10)
    habit.mark_done(today)
    habit.mark_done(today - timedelta(days=1))
    assert habit.current_streak(today) == 2


def test_relapse_message_only_after_broken_streak():
    habit = Habit("Exercise", "I am someone who exercises daily")
    today = date(2024, 6, 10)
    habit.mark_done(today - timedelta(days=1))
    assert habit.relapse_message(today) is not None
    habit.mark_done(today)
    assert habit.relapse_message(today) is None


def test_win_log_recent_filters_by_days():
    log = WinLog()
    log.log("Shipped a feature", day=date.today())
    log.log("Old win", day=date.today() - timedelta(days=30))
    assert len(log.recent(days=7)) == 1


# --- reframe ---

def test_detect_all_or_nothing_distortion():
    distortions = detect_distortions("I always mess everything up, every time.")
    assert "all_or_nothing" in distortions


def test_reframe_returns_prompt_per_distortion():
    result = reframe("This is a disaster, I can't handle it, everyone thinks I'm a failure.")
    assert "catastrophizing" in result.distortions_detected
    assert "labeling" in result.distortions_detected
    assert len(result.prompts) >= 2


def test_reframe_neutral_thought_gets_default_prompt():
    result = reframe("The meeting got rescheduled to tomorrow.")
    assert result.distortions_detected == []
    assert len(result.prompts) == 1


# --- values ---

def test_generate_affirmations_uses_declared_values():
    profile = ValueProfile(values=["honesty"], goals=["run a marathon"])
    affirmations = generate_affirmations(profile, n=5, seed=1)
    assert any("honesty" in a or "marathon" in a for a in affirmations)


def test_score_decision_against_values():
    profile = ValueProfile(values=["family", "growth"], goals=[])
    result = score_decision_against_values("Taking this job means more growth but less family time", profile)
    assert "growth" in result["aligned_values"]
    assert "family" in result["aligned_values"]


# --- focus_timer ---

def test_weekly_report_aggregates_completed_sessions():
    monday = datetime(2024, 6, 10, 9, 0)
    s1 = FocusSession(start=monday, planned_minutes=25)
    s1.log_distraction("phone buzzed")
    s1.finish(end=monday + timedelta(minutes=25))
    report = weekly_report([s1], week_of=monday.date())
    assert report["sessions"] == 1
    assert report["total_focus_minutes"] == 25.0
    assert report["total_distractions"] == 1


# --- digital_wellbeing ---

def test_analyze_usage_flags_over_limit_categories():
    result = analyze_usage({"social_media": 150, "productivity": 100})
    assert "social_media" in result["categories_over_limit"]
    assert "productivity" not in result["categories_over_limit"]
    assert len(result["suggestions"]) >= 1


# --- goals ---

def test_decompose_and_check_in_goal():
    goal = decompose_goal("Run a marathon", ["Week 1: run 5k", "Week 2: run 8k"], start_date=date(2024, 1, 1))
    check_in(goal, 1, True)
    summary = progress_summary(goal)
    assert summary["weeks_done"] == 1
    assert summary["progress_pct"] == 50.0


def test_current_week_number_increments():
    goal = decompose_goal("Goal", ["a", "b", "c"], start_date=date(2024, 1, 1))
    assert current_week_number(goal, today=date(2024, 1, 10)) == 2


# --- accountability ---

def test_partnership_requires_both_checkins_for_success():
    p = Partnership("Alice", "Bob")
    day = date(2024, 6, 10)
    p.check_in("Alice", day)
    status = p.week_status(day)
    assert status["both_checked_in"] is False
    p.check_in("Bob", day)
    assert p.week_status(day)["both_checked_in"] is True


def test_mutual_streak_counts_consecutive_weeks():
    p = Partnership("Alice", "Bob")
    week1 = date(2024, 6, 10)
    week2 = week1 + timedelta(weeks=1)
    for person in ("Alice", "Bob"):
        p.check_in(person, week1)
        p.check_in(person, week2)
    assert p.mutual_streak(today=week2) == 2


# --- breathing ---

def test_generate_session_returns_expected_phase_count():
    session = generate_session("box", cycles=2)
    assert len(session) == 8  # 4 phases x 2 cycles


def test_session_duration_matches_pattern():
    assert session_duration_seconds("4-7-8", cycles=1) == 19


def test_recommend_pattern_scales_with_stress():
    assert recommend_pattern(9) == "4-7-8"
    assert recommend_pattern(5) == "box"
    assert recommend_pattern(1) == "coherent"


# --- future_letter ---

def test_future_letter_not_due_before_delivery_date():
    box = FutureLetterBox()
    box.write("Me", "Hello future me", deliver_on=date.today() + timedelta(days=30))
    assert box.due_letters(today=date.today()) == []


def test_future_letter_due_on_delivery_date():
    box = FutureLetterBox()
    letter = box.write("Me", "Hello future me", deliver_on=date.today() + timedelta(days=1))
    due = box.due_letters(today=date.today() + timedelta(days=1))
    assert due == [letter]
    assert letter.delivered is True


def test_future_letter_rejects_past_delivery_date():
    box = FutureLetterBox()
    with pytest.raises(ValueError):
        box.write("Me", "text", deliver_on=date.today())


# --- life_dashboard ---

def test_weekly_review_flags_imbalance():
    scores = [LifeDomainScore("health", 8), LifeDomainScore("finance", 3),
              LifeDomainScore("learning", 7), LifeDomainScore("relationships", 6)]
    result = weekly_review(scores)
    assert result["weakest_domain"] == "finance"
    assert "finance" in result["focus_suggestion"]
