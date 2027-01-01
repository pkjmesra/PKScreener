"""Offline tests for the alert log (when alerts were generated/sent) and alert-time lookup."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from pkscreener.classes.AlertLog import AlertLog

IST = timezone(timedelta(hours=5, minutes=30))


class _Cur:
    def __init__(self, cur):
        self.cur = cur

    def fetchall(self):
        return self.cur.fetchall()


class _FakeDB:
    sqlitePath = "memory"

    def __init__(self):
        self.con = sqlite3.connect(":memory:")
        self.con.execute(
            "CREATE TABLE alertlog(id INTEGER PRIMARY KEY AUTOINCREMENT, runDate TEXT, category TEXT, title TEXT, "
            "generatedAt TEXT, sentAt TEXT, recipient TEXT, symbolCount INTEGER, symbols TEXT)")

    def execute_query(self, q, params=None, commit=False):
        cur = self.con.execute(q, params or ())
        if commit:
            self.con.commit()
        return _Cur(cur)


@pytest.fixture(autouse=True)
def clean():
    AlertLog.reset()
    yield
    AlertLog.reset()


def results(symbols_prices):
    return pd.DataFrame({"Stock": list(symbols_prices), "LTP": [str(v) for v in symbols_prices.values()]})


def test_generated_then_sent_is_logged_with_prices_and_both_times():
    db = _FakeDB()
    gen = datetime(2027, 1, 4, 10, 12, 5, tzinfo=IST)
    sent = gen + timedelta(seconds=40)
    AlertLog.mark_generated("X > Volume Scanners", category="X_12_9", results=results({"TCS": "3,500.5", "INFY": 1500}), now=gen)
    assert AlertLog.mark_sent("X > Volume Scanners", recipient="-100123", now=sent, db=db) is True
    rows = AlertLog.alerts_for_day("2027-01-04", db=db)
    assert len(rows) == 1
    r = rows[0]
    assert r["generatedAt"] == gen.isoformat() and r["sentAt"] == sent.isoformat()
    assert r["symbols"] == {"TCS": 3500.5, "INFY": 1500.0} and r["symbolCount"] == 2


def test_media_group_burst_is_logged_once_but_a_later_alert_again():
    db = _FakeDB()
    t0 = datetime(2027, 1, 4, 10, 0, tzinfo=IST)
    assert AlertLog.mark_sent("T", "u", now=t0, db=db)
    assert not AlertLog.mark_sent("T", "u", now=t0 + timedelta(seconds=5), db=db)
    assert AlertLog.mark_sent("T", "u", now=t0 + timedelta(minutes=30), db=db)
    assert AlertLog.mark_sent("T", "other", now=t0 + timedelta(seconds=5), db=db)
    assert len(AlertLog.alerts_for_day("2027-01-04", db=db)) == 3


def test_logging_never_raises_when_database_is_broken():
    class Broken:
        sqlitePath = "x"

        def execute_query(self, *a, **k):
            raise RuntimeError("db down")

    assert AlertLog.mark_sent("T", "u", db=Broken()) is False
    assert AlertLog.alerts_for_day("2027-01-04", db=Broken()) == []


@pytest.mark.parametrize("a,b", [
    ("X:12:9:2.5", "X_12_9_2.5_0"), ("C:12:9:2.5:", "X_12_9_2.5"), ("P_1_5", "x > P_1_5 > scan"),
    ("X:12:9", "X_12_9_D_0"),
])
def test_category_spellings_of_the_same_scan_match(a, b):
    assert AlertLog.normalize_category(a) == AlertLog.normalize_category(b)


def test_alert_time_is_the_earliest_generation_of_that_scan_only():
    rows = [
        {"category": "X_12_9", "title": "t", "generatedAt": "2027-01-04T11:30:00+05:30", "sentAt": "2027-01-04T11:30:30+05:30"},
        {"category": "X_12_9", "title": "t", "generatedAt": "2027-01-04T09:58:10+05:30", "sentAt": "2027-01-04T09:58:40+05:30"},
        {"category": "P_1_5", "title": "p", "generatedAt": "2027-01-04T09:20:00+05:30", "sentAt": None},
    ]
    got = AlertLog.alert_time_for("C:12:9:", "2027-01-04", rows=rows)
    assert got.hour == 9 and got.minute == 58 and got.utcoffset() == timedelta(hours=5, minutes=30)
    assert AlertLog.alert_time_for("X:12:7", "2027-01-04", rows=rows) is None
    fallback = [{"category": "X_1", "title": "t", "generatedAt": None, "sentAt": "2027-01-04T10:01:00+05:30"}]
    assert AlertLog.alert_time_for("X_1", "2027-01-04", rows=fallback).minute == 1


def test_subscriber_alerts_are_logged_with_time_and_a_summary_row_per_user():
    """notifySubscribers: one alertssummary row and one alertlog row (sentAt) per subscriber."""
    from unittest.mock import MagicMock

    import pkscreener.classes.AlertSubscriptions as A

    db = _FakeDB()
    db.usersForScannerJobId = lambda scannerJobId=None, *a, **k: ["7", "8", ""]
    db.addAlertSummary = MagicMock(return_value=True)
    sender = MagicMock()
    assert A.notifySubscribers(db, "X:12:23:D", "new stocks", sender=sender) == ["7", "8"]
    assert [c.kwargs["user_id"] for c in db.addAlertSummary.call_args_list] == [7, 8]
    assert all(c.kwargs["scanner_id"] == "X_12_23" for c in db.addAlertSummary.call_args_list)
    rows = AlertLog.alerts_for_day(datetime.now(IST).strftime("%Y-%m-%d"), db=db)
    assert sorted(r["recipient"] for r in rows) == ["7", "8"]
    assert all(r["category"] == "X_12_23" and r["sentAt"] and r["generatedAt"] for r in rows)
