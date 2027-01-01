"""Offline tests for the owner Admin Panel: owner gate, audit log, dashboard and intraday report.

Uses an in-memory SQLite fake for the DB. No network, no Telegram, no Turso.
"""
import datetime
import sqlite3
from types import SimpleNamespace

import pandas as pd
import pytest

from pkscreener.classes import AdminPanel


class _Cur:
    def __init__(self, cur):
        self.cur = cur

    def fetchall(self):
        return self.cur.fetchall()


class _FakeDB:
    """Minimal stand-in for DBManager.execute_query over in-memory SQLite."""

    def __init__(self):
        self.con = sqlite3.connect(":memory:")

    def execute_query(self, query, params=None, commit=False):
        cur = self.con.execute(query, params or ())
        if commit:
            self.con.commit()
        return _Cur(cur)


class _BrokenDB:
    def execute_query(self, *a, **k):
        raise RuntimeError("db down")


@pytest.fixture(autouse=True)
def fresh_schema():
    AdminPanel.reset()
    yield
    AdminPanel.reset()


@pytest.fixture
def db():
    return _FakeDB()


def _summary(rows):
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- owner gate
def test_owner_match_is_case_insensitive():
    assert AdminPanel.isOwner(SimpleNamespace(username="itsonlypk"), "Itsonlypk")


def test_non_owner_and_missing_values_are_rejected():
    assert not AdminPanel.isOwner(SimpleNamespace(username="someone"), "Itsonlypk")
    assert not AdminPanel.isOwner(SimpleNamespace(username=None), "Itsonlypk")
    assert not AdminPanel.isOwner(None, "Itsonlypk")
    assert not AdminPanel.isOwner(SimpleNamespace(username="Itsonlypk"), "")


# --------------------------------------------------------------------------- audit log
def test_audit_rows_are_returned_newest_first(db):
    assert AdminPanel.recordAudit(db, "Itsonlypk", "VIEW_DSH", now=datetime.datetime(2027, 1, 1, tzinfo=datetime.timezone.utc))
    AdminPanel.recordAudit(db, "Itsonlypk", "VIEW_AUD", now=datetime.datetime(2027, 1, 2, tzinfo=datetime.timezone.utc))
    rows = AdminPanel.recentAudit(db, limit=10)
    assert [r["action"] for r in rows] == ["VIEW_AUD", "VIEW_DSH"]
    assert rows[0]["actor"] == "Itsonlypk"


def test_audit_failure_never_raises():
    assert AdminPanel.recordAudit(_BrokenDB(), "x", "VIEW_DSH") is False
    assert AdminPanel.recentAudit(_BrokenDB()) == []


# --------------------------------------------------------------------------- dashboard
def test_dashboard_counts_users_paid_models_balance_and_alert_users():
    users = [SimpleNamespace(userid=1), SimpleNamespace(userid=2), SimpleNamespace(userid=3)]
    paying = [
        SimpleNamespace(subscriptionmodel="600", balance=10.5),
        SimpleNamespace(subscriptionmodel="600", balance=None),
        SimpleNamespace(subscriptionmodel="2000", balance="4"),
    ]
    jobs = [SimpleNamespace(userIds=["1", "2"]), SimpleNamespace(userIds=["2"])]
    out = AdminPanel.dashboard(None, users, paying, jobs, alertsToday=[{}, {}])
    assert out["totalUsers"] == 3
    assert out["payingUsers"] == 3
    assert out["paidByModel"] == {"600": 2, "2000": 1}
    assert out["totalAlertBalance"] == 14.5
    assert out["scanJobs"] == 2
    assert out["alertSubscribers"] == 2
    assert out["alertsSentToday"] == 2


def test_dashboard_handles_none_lists():
    out = AdminPanel.dashboard(None, None, None, None, None)
    assert out["totalUsers"] == 0 and out["paidByModel"] == {} and out["alertSubscribers"] == 0


# --------------------------------------------------------------------------- intraday report
def test_record_scan_summary_writes_one_row_per_scan(db):
    df = _summary([
        {"Scan Name": "C:12:9:2.5", "Stocks": 4, "EoD %": 1.2, "DayHigh %": 2.0,
         "Worked@EoD": "3/4", "Worked@High": "4/4", "Outcome": "WORKED"},
        {"Scan Name": "P_1_5", "Stocks": 0, "EoD %": "", "DayHigh %": "",
         "Worked@EoD": "", "Worked@High": "", "Outcome": ""},
        {"Scan Name": "", "Stocks": 9},  # unnamed rows are skipped
    ])
    assert AdminPanel.recordScanSummary(db, df, "2026-12-31") == 2
    count = db.execute_query("SELECT COUNT(*) FROM intraday_scan_summary").fetchall()[0][0]
    assert count == 2


def test_rerunning_the_same_day_replaces_the_scan_row(db):
    df = _summary([{"Scan Name": "C:12:9:2.5", "Stocks": 4, "EoD %": 1.2, "DayHigh %": 2.0,
                    "Worked@EoD": "3/4", "Worked@High": "4/4", "Outcome": "WORKED"}])
    AdminPanel.recordScanSummary(db, df, "2026-12-31")
    AdminPanel.recordScanSummary(db, df, "2026-12-31")
    count = db.execute_query("SELECT COUNT(*) FROM intraday_scan_summary").fetchall()[0][0]
    assert count == 1


def test_record_scan_summary_returns_zero_on_db_failure_and_empty_input(db):
    df = _summary([{"Scan Name": "A", "Stocks": 1}])
    assert AdminPanel.recordScanSummary(_BrokenDB(), df, "2026-12-31") == 0
    assert AdminPanel.recordScanSummary(db, None, "2026-12-31") == 0
    assert AdminPanel.recordScanSummary(db, pd.DataFrame(), "2026-12-31") == 0


def test_report_aggregates_across_days_and_ranks_by_average_eod(db):
    AdminPanel.ensureSchema(db)
    today = datetime.date(2027, 1, 1)
    rows = [
        ("2026-12-29", "A", 2.0, 3.0, "WORKED", 5),
        ("2026-12-30", "A", 4.0, 5.0, "NOT WORKED", 3),
        ("2026-12-31", "B", -1.0, 0.5, "NOT WORKED", 2),
        ("2026-11-01", "C", 50.0, 60.0, "WORKED", 9),  # outside a 30-day window
    ]
    for day, scan, eod, high, outcome, stocks in rows:
        db.execute_query(
            "INSERT INTO intraday_scan_summary(runDate, scanName, stocks, eodPct, dayHighPct, workedEoD, "
            "workedHigh, outcome, recordedAt) VALUES (?, ?, ?, ?, ?, '', '', ?, '')",
            (day, scan, stocks, eod, high, outcome), commit=True)
    report = AdminPanel.intradayReport(db, days=30, today=today)
    assert [r["scanName"] for r in report] == ["A", "B"]  # C is outside the window
    a = report[0]
    assert a["runs"] == 2
    assert a["avgEodPct"] == 3.0
    assert a["workedEoDRuns"] == 1
    assert a["winRate"] == 50.0
    assert a["totalStocks"] == 8
    assert report[1]["winRate"] == 0.0


def test_report_is_empty_when_nothing_recorded_or_db_fails(db):
    assert AdminPanel.intradayReport(db, days=30, today=datetime.date(2027, 1, 1)) == []
    assert AdminPanel.intradayReport(_BrokenDB(), days=30) == []


def test_report_caveat_warns_about_small_samples():
    assert "Small samples" in AdminPanel.reportCaveat()
