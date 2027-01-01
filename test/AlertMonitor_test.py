"""
Alert monitor / subscription fixes: no repeated alert lists after a monitor restart, no plan
offer for an already subscribed scan, one open-of-day notice per user per day, a watchdog
that keeps the monitor running and a monitor whose output stays out of the bot console.
Everything is mocked: no network, no remote DB.
"""
import sqlite3
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

import pkscreener.classes.AlertSubscriptions as A
from pkscreener.classes.MarketMonitor import MarketMonitor
from AlertSubscriptions_test import SCHEMA, SqliteDBManager


@pytest.fixture
def db():
    c = sqlite3.connect(":memory:")
    c.executescript(SCHEMA)
    return SqliteDBManager(c)


def subscribe(db, userId, scanId):
    db.execute_query("INSERT OR IGNORE INTO scannerjobs(scannerId, users) VALUES (?, '')", (scanId,), commit=True)
    db.execute_query("UPDATE scannerjobs SET users = users || ? || ';' WHERE scannerId = ?",
                     (str(userId), scanId), commit=True)


# ---------- already subscribed ----------

def test_subscribed_to_the_scan_directly(db):
    subscribe(db, 11, "P_1_1_12")
    assert A.isUserSubscribedToScan(db, 11, "p_1_1_12")
    assert not A.isUserSubscribedToScan(db, 12, "P_1_1_12")


def test_all_scans_package_does_not_auto_subscribe_unchosen_scans(db):
    # a package makes scans free, but alerts go only to scans the user explicitly chose
    subscribe(db, 11, A.ALL_SCANS_ID)
    assert not A.isUserSubscribedToScan(db, 11, "P_1_5_12")
    subscribe(db, 11, "P_1_5_12")
    assert A.isUserSubscribedToScan(db, 11, "P_1_5_12")


def test_db_failure_means_not_subscribed():
    broken = MagicMock()
    broken.usersForScannerJobId.side_effect = RuntimeError("db down")
    assert A.isUserSubscribedToScan(broken, 11, "P_1_1_12") is False


def _bot():
    import pkscreener.pkscreenerbot as bot
    return bot


def _update(userId=11):
    user = SimpleNamespace(id=userId, username="owner")
    return SimpleNamespace(callback_query=None, message=SimpleNamespace(from_user=user)), MagicMock()


def test_no_plan_offer_when_already_subscribed():
    bot = _bot()
    update, context = _update()
    with patch.object(bot, "alertSubscriptionsAvailable", return_value=True), \
         patch.object(bot, "DBManager"), \
         patch.object(bot.AlertSubs, "isUserSubscribedToScan", return_value=True), \
         patch.object(bot.PKEnvironment, "SUBSCRIPTION_ENABLED", "1", create=True):
        bot.sendSubscriptionOption(update, context, "P_1_1_12")
    sent = context.bot.send_message.call_args.kwargs
    assert "already subscribed" in sent["text"].lower()
    assert "reply_markup" not in sent and "/OTP" not in sent["text"]


def test_plan_offer_still_shown_when_not_subscribed():
    bot = _bot()
    update, context = _update()
    with patch.object(bot, "alertSubscriptionsAvailable", return_value=True), \
         patch.object(bot, "DBManager"), \
         patch.object(bot.AlertSubs, "isUserSubscribedToScan", return_value=False), \
         patch.object(bot.PKEnvironment, "SUBSCRIPTION_ENABLED", "1", create=True):
        bot.sendSubscriptionOption(update, context, "P_1_1_12")
    sent = context.bot.send_message.call_args.kwargs
    assert "/OTP" in sent["text"] and sent["reply_markup"]["inline_keyboard"]


# ---------- open-of-day notice ----------

def test_open_notice_once_per_user_even_after_restart(db, tmp_path):
    subscribe(db, 11, "P_1_1_12")
    subscribe(db, 11, "X_12_9_2.5")
    subscribe(db, 12, A.ALL_SCANS_ID)
    sender = MagicMock()
    first = A.sendMarketOpenNotices(db, A.OpenNoticeLedger(db, "2026-12-24", str(tmp_path)), sender=sender)
    assert first == ["11", "12"] and sender.call_count == 2
    text = sender.call_args_list[0].kwargs["message"]
    assert "P_1_1_12" in text and "X_12_9_2.5" in text
    # a restarted bot builds a new ledger: nobody is told again
    again = A.sendMarketOpenNotices(db, A.OpenNoticeLedger(db, "2026-12-24", str(tmp_path)), sender=sender)
    assert again == [] and sender.call_count == 2
    # next day everyone is told again
    nextDay = A.sendMarketOpenNotices(db, A.OpenNoticeLedger(db, "2026-12-25", str(tmp_path)), sender=sender)
    assert nextDay == ["11", "12"]


def test_user_who_subscribed_during_market_hours_gets_no_notice(db, tmp_path):
    subscribe(db, 11, "P_1_1_12")
    ledger = A.OpenNoticeLedger(db, "2026-12-24", str(tmp_path))
    assert ledger.mark(11) is True      # subscribed after the open
    assert ledger.mark(11) is False
    sender = MagicMock()
    assert A.sendMarketOpenNotices(db, ledger, sender=sender) == []
    sender.assert_not_called()


def test_open_notice_ledger_falls_back_to_local_file_when_db_is_down(tmp_path):
    broken = MagicMock()
    broken.execute_query.side_effect = RuntimeError("db down")
    ledger = A.OpenNoticeLedger(broken, "2026-12-24", str(tmp_path))
    assert ledger.mark(11) is True
    assert A.OpenNoticeLedger(broken, "2026-12-24", str(tmp_path)).mark(11) is False


# ---------- no repeated list after a monitor restart ----------

def _monitor():
    m = MarketMonitor.__new__(MarketMonitor)
    MarketMonitor.__init__(m, monitors=["X:12:9:2.5", "X:12:23"], maxNumResultsPerRow=3,
                           maxNumColsInEachResult=6, maxNumRowsInEachResult=10, maxNumResultRowsInMonitor=2,
                           pinnedIntervalWaitSeconds=30, alertOptions=[])
    return m


def test_restarted_monitor_does_not_repeat_the_same_stocks(tmp_path):
    results = pd.DataFrame({"LTP": [1, 2]}, index=["BBL", "KIOCL"])
    with patch("pkscreener.classes.MarketMonitor.Archiver.get_user_data_dir", return_value=str(tmp_path)):
        first = _monitor()
        first.saveMonitorResultStocks(results, screenOptions="X:12:9:2.5")
        assert sorted(first.alertStocks) == ["BBL", "KIOCL"]
        restarted = _monitor()                      # new process: all in-memory state is gone
        restarted.saveMonitorResultStocks(results, screenOptions="X:12:9:2.5")
        assert restarted.alertStocks == []
        grown = pd.DataFrame({"LTP": [1, 2, 3]}, index=["BBL", "KIOCL", "AEROFLEX"])
        restarted.saveMonitorResultStocks(grown, screenOptions="X:12:9:2.5")
        assert restarted.alertStocks == ["AEROFLEX"]  # genuinely new stocks still alert


def test_alerted_state_is_per_scan_not_per_rotating_slot(tmp_path):
    a = pd.DataFrame({"LTP": [1]}, index=["BBL"])
    with patch("pkscreener.classes.MarketMonitor.Archiver.get_user_data_dir", return_value=str(tmp_path)):
        m = _monitor()
        m.saveMonitorResultStocks(a, screenOptions="X:12:9:2.5")
        m.monitorIndex = 1                          # the slot has moved on, as currentMonitorOption does
        m.saveMonitorResultStocks(a, screenOptions="X:12:9:2.5")
        assert m.alertStocks == []


# ---------- monitor process: own process, quiet console, kept alive ----------

def test_monitor_output_goes_to_a_log_file_not_the_bot_console(tmp_path):
    bot = _bot()
    with patch("PKDevTools.classes.Archiver.get_user_data_dir", return_value=str(tmp_path)), \
         patch.object(bot, "subscriptionMonitorArgs", return_value=["pkscreener", "-a", "Y"]), \
         patch("subprocess.Popen") as popen:
        bot._spawnSubscriptionMonitor(["X:12:9:2.5"])
    kwargs = popen.call_args.kwargs
    assert kwargs["stdout"] is kwargs["stderr"] and kwargs["stdout"] is not None
    assert kwargs["stdout"].name.endswith("subscription_monitor.log")
    assert kwargs["start_new_session"] is True


def test_watchdog_keeps_trying_and_survives_errors():
    bot = _bot()
    stop = threading.Event()
    calls = []

    def launch():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        if len(calls) == 3:
            stop.set()

    with patch.object(bot, "launchSubscriptionMonitor", side_effect=launch):
        bot.subscriptionMonitorWatchdog(stop_event=stop, interval=0)
    assert len(calls) == 3


def test_watchdog_not_started_when_subscriptions_are_disabled():
    bot = _bot()
    with patch.object(bot, "watchdog_started", False), \
         patch.object(bot.AlertSubs, "isSubscriptionEnabled", return_value=False), \
         patch.object(bot.threading, "Thread") as thread:
        assert bot.startSubscriptionWatchdog() is False
    thread.assert_not_called()
