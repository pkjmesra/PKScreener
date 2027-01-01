"""Offline tests for the arrow-key analysis-day picker (pure logic, no terminal)."""
from datetime import date, datetime

from pkscreener.classes.tui.date_picker import latest_session, pick_date, step_date

FRI = date(2026, 12, 25)
MON = date(2026, 12, 28)


def test_left_right_skip_weekends():
    assert step_date(MON, "LEFT", MON) == FRI
    assert step_date(FRI, "RIGHT", MON) == MON


def test_up_down_move_one_week_and_clamp_to_latest():
    assert step_date(date(2026, 12, 21), "UP", MON) == MON
    assert step_date(MON, "UP", MON) == MON          # never past the latest session
    assert step_date(MON, "DOWN", MON) == date(2026, 12, 21)


def test_clamped_to_364_days_back():
    assert step_date(date(2026, 1, 5), "DOWN", MON) >= date(2025, 12, 29)


def test_latest_session_on_weekend_is_friday():
    assert latest_session(datetime(2026, 12, 27, 10, 0)) == FRI


def test_pick_confirm_cancel():
    keys = iter(["LEFT", "LEFT", "RETURN"])
    assert pick_date(lambda: next(keys), lambda c, l: None, datetime(2026, 12, 28)) == "2026-12-24"
    keys = iter(["LEFT", "CANCEL"])
    assert pick_date(lambda: next(keys), lambda c, l: None, datetime(2026, 12, 28)) is None
