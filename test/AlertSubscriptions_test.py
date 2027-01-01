"""Fast, network-free tests for bot alert subscriptions.

The real PKDevTools DBManager SQL runs against an in-memory SQLite database that has the
remote schema (users, alertsubscriptions, scannerjobs, alertssummary), so the charge, the
subscriber registration and the "survives a restart" behaviour are exercised for real.
"""
import re
import sqlite3
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from PKDevTools.classes.DBManager import DBManager

import pkscreener.classes.AlertSubscriptions as A
from pkscreener.classes.MarketMonitor import MarketMonitor

SCHEMA = """
CREATE TABLE users(userid INTEGER PRIMARY KEY, username TEXT, name TEXT, email TEXT, mobile TEXT,
                   otpvaliduntil TEXT, totptoken TEXT, subscriptionmodel TEXT, lastotp TEXT);
CREATE TABLE alertsubscriptions(userId INTEGER PRIMARY KEY, balance REAL DEFAULT 0, scannerJobs TEXT DEFAULT '');
CREATE TABLE scannerjobs(scannerId TEXT PRIMARY KEY, users TEXT DEFAULT '');
CREATE TABLE alertssummary(userId INTEGER, scannerId TEXT, timestamp TEXT);
"""


class SqliteDBManager(DBManager):
    """The real DBManager logic on a shared in-memory connection (a new instance = a bot restart)."""

    def __init__(self, conn):
        self.libsql_available = False
        self.url = self.token = None
        self.conn = conn

    def connection(self):
        return self.conn


@pytest.fixture(autouse=True)
def every_day_is_a_trading_day(monkeypatch):
    """These tests use dates relative to today, which can be a weekend or holiday when they run.
    DBManager skips charging on such days (tested in PKDevTools); here every day may charge."""
    monkeypatch.setattr(DBManager, "_isTradingDay", staticmethod(lambda ymd: True), raising=False)


@pytest.fixture
def conn():
    if hasattr(DBManager, "_schemaReadyFor"):
        DBManager._schemaReadyFor.clear()  # each in-memory DB needs its own plans table
    c = sqlite3.connect(":memory:")
    c.executescript(SCHEMA)
    return c


@pytest.fixture
def db(conn):
    return SqliteDBManager(conn)


def fund(db, userId, balance, jobs=""):
    db.execute_query("INSERT INTO alertsubscriptions(userId, balance, scannerJobs) VALUES (?,?,?)",
                     (userId, balance, jobs), commit=True)


def add_alert(db, userId, scanId, time="23:59:59", day=None):
    from PKDevTools.classes.PKDateUtilities import PKDateUtilities
    db.execute_query("INSERT INTO alertssummary(userId, scannerId, timestamp) VALUES (?,?,?)",
                     (userId, scanId, f"{day or PKDateUtilities.YmdStringFromDate()} {time}"), commit=True)


def balance_of(db, userId):
    return db.alertsForUser(userId).balance


# ---------- scan id handling ----------

@pytest.mark.parametrize("raw,expected", [
    ("X_12_9_2.5", "X_12_9_2.5"),
    ("x:12:9:2.5:D:D", "X_12_9_2.5"),
    ("  X:12:23 ", "X_12_23"),
    ("X:12:9:2.5:>|X:0:31:", "X_12_9_2.5_>|X_0_31"),
    ("", ""),
    (None, ""),
])
def test_canonical_scan_id(raw, expected):
    assert A.canonicalScanId(raw) == expected


def test_single_scan_maps_to_monitor_option():
    assert A.monitorOptionForScanId("X_12_9_2.5") == "X:12:9:2.5"
    assert A.monitorOptionForScanId("X_12_23") == "X:12:23"


def test_predefined_piped_scan_maps_to_its_pipeline_for_the_chosen_index():
    assert A.monitorOptionForScanId("P_1_1_12") == "X:12:9:2.5:>|X:0:31:>|X:0:23:>|X:0:27:"
    assert A.monitorOptionForScanId("P_1_2_14") == "X:14:9:2.5:>|X:0:31:>|X:0:27:"


def test_custom_piped_scan_round_trips():
    option = "X:12:9:2.5:>|X:0:31"
    assert A.monitorOptionForScanId(A.canonicalScanId(option)) == option


@pytest.mark.parametrize("bad", ["", "hello", "P_1_999_12", "P_1_1", "/start"])
def test_unsupported_scan_ids_have_no_monitor_option(bad):
    assert A.monitorOptionForScanId(bad) is None


def test_prices():
    assert A.priceForScan("X_12_9_2.5") == 31
    assert A.priceForScan("P_1_1_12") == 40
    assert A.priceForScan("X_12_9_2.5_>|X_0_31") == 40


@pytest.mark.parametrize("value,expected", [("1", True), ("0", False), ("", False), (None, False), ("abc", False)])
def test_subscription_flag(value, expected):
    with patch.object(A, "PKEnvironment") as env:
        env.return_value.SUBSCRIPTION_ENABLED = value
        assert A.isSubscriptionEnabled() is expected


def test_module_never_touches_tick_or_instrument_settings():
    import inspect
    import re
    source = inspect.getsource(A)
    # only the mention in the docstring is allowed: no reads of, or writes to, those variables
    assert not re.search(r"(PKEnvironment\(\)\.DB_|environ[^\n]*DB_(TICKS|TYPE)|getenv\([^)]*DB_)", source)


# ---------- subscribe / charge ----------

def test_subscribe_charges_once_and_registers_subscriber(db):
    fund(db, 1, 100)
    assert A.subscribeUser(db, 1, "X_12_9_2.5") == (A.SUBSCRIBED, 69)
    assert balance_of(db, 1) == 69
    assert db.alertsForUser(1).scannerJobs == ["X_12_9_2.5"]
    assert db.usersForScannerJobId("X_12_9_2.5") == ["1"]


def test_subscribe_with_exactly_enough_balance_leaves_zero(db):
    fund(db, 1, 31)
    assert A.subscribeUser(db, 1, "X_12_23") == (A.SUBSCRIBED, 0)


@pytest.mark.parametrize("balance", [0, 30.99])
def test_insufficient_balance_never_subscribes_or_charges(db, balance):
    fund(db, 1, balance)
    assert A.subscribeUser(db, 1, "X_12_23")[0] == A.INSUFFICIENT_BALANCE
    assert balance_of(db, 1) == balance
    assert db.usersForScannerJobId("X_12_23") == []
    assert A.activeScanOptions(db) == {}


def test_user_without_any_balance_row_cannot_subscribe(db):
    assert A.subscribeUser(db, 7, "X_12_23")[0] == A.INSUFFICIENT_BALANCE
    assert db.alertsForUser(7) is None


def test_piped_scan_costs_more(db):
    fund(db, 1, 35)
    assert A.subscribeUser(db, 1, "P_1_1_12")[0] == A.INSUFFICIENT_BALANCE
    fund(db, 2, 40)
    assert A.subscribeUser(db, 2, "P_1_1_12") == (A.SUBSCRIBED, 0)


def test_second_tap_does_not_charge_again(db):
    fund(db, 1, 100)
    A.subscribeUser(db, 1, "X_12_23")
    assert A.subscribeUser(db, 1, "x:12:23") == (A.ALREADY_SUBSCRIBED, 69)
    assert balance_of(db, 1) == 69


def test_lost_race_cannot_overdraw(db, monkeypatch):
    """Legacy (pre-plans PKDevTools) path: balance read as sufficient, spent before the charge ran."""
    monkeypatch.delattr(DBManager, "subscribeToScan", raising=False)
    fund(db, 1, 40)
    real = db.alertsForUser
    stale = real(1)
    calls = []

    def stale_then_real(userID, user=None):
        calls.append(1)
        return stale if len(calls) == 1 else real(userID, user)

    db.alertsForUser = stale_then_real
    db.execute_query("UPDATE alertsubscriptions SET balance = 5 WHERE userId = 1", commit=True)
    status, _ = A.subscribeUser(db, 1, "X_12_23")
    assert status == A.INSUFFICIENT_BALANCE
    assert balance_of(db, 1) == 5
    assert db.usersForScannerJobId("X_12_23") == []


def test_failed_registration_refunds_the_charge(db, monkeypatch):
    """Legacy (pre-plans PKDevTools) path refunds; the plans path rolls the transaction back."""
    monkeypatch.delattr(DBManager, "subscribeToScan", raising=False)
    fund(db, 1, 100)
    db.topUpScannerJobs = MagicMock(return_value=False)
    assert A.subscribeUser(db, 1, "X_12_23")[0] == A.ERROR
    assert balance_of(db, 1) == 100
    assert "X_12_23" not in db.alertsForUser(1).scannerJobs


def test_many_scans_and_many_users_are_kept_separate(db):
    fund(db, 1, 200)
    fund(db, 2, 200)
    A.subscribeUser(db, 1, "X_12_9_2.5")
    A.subscribeUser(db, 1, "X_12_23")
    A.subscribeUser(db, 2, "X_12_23")
    assert sorted(db.usersForScannerJobId("X_12_23")) == ["1", "2"]
    assert db.usersForScannerJobId("X_12_9_2.5") == ["1"]
    assert sorted(db.alertsForUser(1).scannerJobs) == ["X_12_23", "X_12_9_2.5"]


# ---------- persistence across a bot restart ----------

def test_subscriptions_are_read_back_from_the_db_after_a_restart(conn):
    first_run = SqliteDBManager(conn)
    fund(first_run, 1, 200)
    A.subscribeUser(first_run, 1, "X_12_9_2.5")
    A.subscribeUser(first_run, 1, "P_1_2_14")
    restarted = SqliteDBManager(conn)  # fresh process, nothing in memory
    assert A.activeScanOptions(restarted) == {
        "X_12_9_2.5": "X:12:9:2.5",
        "P_1_2_14": "X:14:9:2.5:>|X:0:31:>|X:0:27:",
    }


def test_active_scan_options_skip_scans_nobody_follows_or_cannot_run(db):
    db.execute_query("INSERT INTO scannerjobs VALUES ('X_12_23', '')", commit=True)
    db.execute_query("INSERT INTO scannerjobs VALUES ('GARBAGE', '5')", commit=True)
    db.execute_query("INSERT INTO scannerjobs VALUES ('X_12_28', ';5')", commit=True)
    assert A.activeScanOptions(db) == {"X_12_28": "X:12:28"}


def test_unsubscribing_removes_the_scan_from_the_next_restart(conn):
    db = SqliteDBManager(conn)
    fund(db, 1, 100)
    A.subscribeUser(db, 1, "X_12_23")
    db.removeScannerJob(1, "X_12_23")
    assert A.activeScanOptions(SqliteDBManager(conn)) == {}


# ---------- alert fan-out ----------

def test_alert_goes_to_every_subscriber_and_is_recorded(db):
    for uid in (1, 2, 3):
        fund(db, uid, 100)
    A.subscribeUser(db, 1, "X_12_23")
    A.subscribeUser(db, 2, "X_12_23")
    A.subscribeUser(db, 3, "X_12_9_2.5")
    sender = MagicMock()
    assert A.notifySubscribers(db, "X:12:23:D", "new stocks", sender=sender) == ["1", "2"]
    assert sorted(c.kwargs["userID"] for c in sender.call_args_list) == [1, 2]
    assert all(c.kwargs["message"] == "new stocks" for c in sender.call_args_list)
    rows = db.execute_query("SELECT userId, scannerId FROM alertssummary ORDER BY userId").fetchall()
    assert rows == [(1, "X_12_23"), (2, "X_12_23")]


def test_alert_skips_blank_entries_and_survives_one_failed_send(db):
    db.execute_query("INSERT INTO scannerjobs VALUES ('X_12_23', ';1;;2;abc')", commit=True)
    sender = MagicMock(side_effect=[RuntimeError("blocked"), None])
    assert A.notifySubscribers(db, "X_12_23", "m", sender=sender) == ["2"]


def test_no_subscribers_sends_nothing(db):
    sender = MagicMock()
    assert A.notifySubscribers(db, "X_12_23", "m", sender=sender) == []
    sender.assert_not_called()


# ---------- capturing user data ----------

def tg(id=1, username="Alice", first="Alice", last="Smith"):
    return SimpleNamespace(id=id, username=username, first_name=first, last_name=last)


def test_profile_never_stores_the_text_none():
    assert A.telegramProfile(tg(username=None, first="Bob", last=None)) == ("", "Bob")
    assert A.telegramProfile(tg(username="  Al  ", first="A", last="B")) == ("Al", "A B")
    assert A.telegramProfile(tg(username=None, first=None, last=None)) == ("", "")


def test_profile_sync_updates_changed_fields_only(db):
    db.execute_query("INSERT INTO users(userid, username, name, totptoken, subscriptionmodel) VALUES (1,'old','Old Name','tok','0')", commit=True)
    assert A.syncUserProfile(db, tg(1, "NewHandle", "New", "Name")) is True
    row = db.getUserByID(1)[0]
    assert (row.username, row.name, row.totptoken) == ("newhandle", "New Name", "tok")
    assert A.syncUserProfile(db, tg(1, "NewHandle", "New", "Name")) is False


def test_profile_sync_ignores_unknown_user(db):
    assert A.syncUserProfile(db, tg(99)) is False


# ---------- monitor -> subscribers ----------

@pytest.fixture
def monitor():
    # Built outside the singleton so the shared MarketMonitor other tests use is left untouched.
    instance = MarketMonitor.__new__(MarketMonitor)
    MarketMonitor.__init__(instance, monitors=["X:12:9:2.5", "X:12:23"], maxNumResultsPerRow=3,
                           maxNumColsInEachResult=6, maxNumRowsInEachResult=10, maxNumResultRowsInMonitor=2,
                           pinnedIntervalWaitSeconds=0, alertOptions=[])
    return instance


def results(*stocks):
    return pd.DataFrame({"Stock": list(stocks), "LTP": ["100.5"] * len(stocks),
                         "%Chng": ["1.2% (x)"] * len(stocks), "52Wk-H": ["110"] * len(stocks),
                         "RSI": ["60"] * len(stocks), "volume": ["2.5"] * len(stocks)}).set_index("Stock")


def test_new_stocks_alert_only_the_subscribers_of_that_scan(monitor):
    df = results("AAA", "BBB", "CCC")
    monitor._alertSourceDf = df
    monitor.alertStocks = ["BBB"]
    with patch.object(A, "isSubscriptionEnabled", return_value=True), \
            patch.object(A, "notifySubscribers", return_value=["1"]) as notify, \
            patch("PKDevTools.classes.DBManager.DBManager", return_value=MagicMock()):
        assert monitor._notifySubscribers("X:12:9:2.5:D:D", "Some > Scan", "10:00:00") == ["1"]
    scan_id, message = notify.call_args.args[1], notify.call_args.args[2]
    assert A.canonicalScanId(scan_id) == "X_12_9_2.5"
    assert "BBB" in message and "AAA" not in message and "CCC" not in message


def test_no_alert_without_new_stocks_or_when_subscriptions_are_off(monitor):
    monitor._alertSourceDf = results("AAA")
    with patch.object(A, "notifySubscribers") as notify:
        monitor.alertStocks = []
        with patch.object(A, "isSubscriptionEnabled", return_value=True):
            assert monitor._notifySubscribers("X:12:9:2.5", "m", "t") == []
        monitor.alertStocks = ["AAA"]
        with patch.object(A, "isSubscriptionEnabled", return_value=False):
            assert monitor._notifySubscribers("X:12:9:2.5", "m", "t") == []
    notify.assert_not_called()


def test_alert_failure_never_breaks_the_monitor(monitor):
    monitor._alertSourceDf = results("AAA")
    monitor.alertStocks = ["AAA"]
    with patch.object(A, "isSubscriptionEnabled", return_value=True), \
            patch.object(A, "notifySubscribers", side_effect=RuntimeError("db down")), \
            patch("PKDevTools.classes.DBManager.DBManager", return_value=MagicMock()):
        assert monitor._notifySubscribers("X:12:9:2.5", "m", "t") == []


# ---------- plans (weekly / monthly / auto-renew credits) ----------

has_plans = hasattr(DBManager, "subscribeToScan")
needs_plans = pytest.mark.skipif(not has_plans, reason="installed PKDevTools predates subscription plans")


@pytest.fixture
def fresh_plan_schema():
    if has_plans:
        DBManager._schemaReadyFor.clear()
    yield
    if has_plans:
        DBManager._schemaReadyFor.clear()


def test_prices_match_the_package_list():
    assert A.priceForScan("X_12_23", A.DAILY) == 31       # One_Regular_Scan_Alerts_1_Day
    assert A.priceForScan("P_1_2_14", A.DAILY) == 40      # One_Piped_Scan_Alerts_1_Day
    assert A.priceForScan("X_12_23", A.CREDITS) == 31 and A.priceForScan("P_1_2_14", A.CREDITS) == 40
    for plan, price in {A.ALL_1D: 130, A.ALL_1W: 600, A.ALL_1M: 2000, A.ALL_6M: 11000, A.ALL_1Y: 22000}.items():
        assert A.priceForScan("X_12_23", plan) == price == A.priceForScan("P_1_2_14", plan)  # not per scan
    assert A.priceForScan("X_12_23", "bogus") == 31  # unknown plan falls back to one daily scan


@pytest.mark.parametrize("data,expected", [
    ("SUB_X_12_23", (A.DAILY, "X_12_23")),
    ("SUBC_P_1_2_14", (A.CREDITS, "P_1_2_14")),
    ("subc_x_12_23", (A.CREDITS, "X_12_23")),
    ("SUBA1D_ALL", (A.ALL_1D, "ALL")),
    ("SUBA1W_ALL", (A.ALL_1W, "ALL")),
    ("SUBA1M_X_12_9_2.5", (A.ALL_1M, "ALL")),  # the scan in the button does not matter for a package
    ("SUBA6M_ALL", (A.ALL_6M, "ALL")),
    ("SUBA1Y_ALL", (A.ALL_1Y, "ALL")),
    ("CAN_X_12_23", None),
    ("", None),
    (None, None),
])
def test_parse_subscribe_callback(data, expected):
    assert A.parseSubscribeCallback(data) == expected


def test_callback_pattern_matches_every_button():
    import re
    for row in A.planButtons("P_1_2_14"):
        assert re.match(A.CALLBACK_PATTERN, row[0]["callback_data"])
    assert not re.match(A.CALLBACK_PATTERN, "CAN_X_12_23")


def test_plan_buttons_fit_telegram_limit_roundtrip_and_show_prices():
    for scan in ("X_12_23", "X_12_9_2.5", "P_1_2_14", "P_1_20_4"):
        rows = A.planButtons(scan)
        assert len(rows) == len(A.PLANS) == 7  # one row per package; auto-renew is a follow-up question
        for row in rows:
            data = row[0]["callback_data"]
            assert len(data.encode()) <= 64
            assert A.parseSubscribeCallback(data) is not None or A.parseRenewChoiceRequest(data) is not None
    texts = [r[0]["text"] for r in A.planButtons("X_12_23")]
    assert "₹ 31/day" in texts[1] and any("All_Scans_1_Year - ₹ 22000" in t for t in texts)
    assert not any(r[0]["callback_data"].startswith("SUBR") for r in A.planButtons("X_12_23"))
    assert sum(r[0]["callback_data"].startswith("SUBQ") for r in A.planButtons("X_12_23")) == 5
    assert "₹ 40" in A.planButtons("P_1_2_14")[0][0]["text"]


def test_all_scans_catalog_default_and_configured(monkeypatch):
    from pkscreener.classes import ConfigManager
    cm = ConfigManager.tools()
    monkeypatch.setattr(cm, "allScansCatalog", "", raising=False)
    default = A.allScansCatalog()
    assert default[0] == "P_1_1_12" and len(default) > 10 and all(A.monitorOptionForScanId(x) for x in default)
    monkeypatch.setattr(cm, "allScansCatalog", "x_12_23, P_1_2_14", raising=False)
    assert A.allScansCatalog() == ["X_12_23", "P_1_2_14"]


def test_describe_plan_lines():
    assert "today only" in A.describePlan({"scannerId": "X_12_23", "plan": A.DAILY})
    line = A.describePlan({"scannerId": "ALL", "plan": A.ALL_1M, "validUntil": "2027-01-23"})
    assert line.startswith("All scans") and "until 2027-01-23" in line
    assert "auto-renews" in A.describePlan({"scannerId": "X_12_23", "plan": A.CREDITS, "price": 31})


def test_end_of_subscription_notices():
    notices = A.endOfSubscriptionNotices({"lapsed": [(1, "X_12_23")], "expired": [(2, "P_1_2_14")], "restored": []})
    assert [u for u, _ in notices] == [1, 2]
    assert "balance" in notices[0][1] and "ended" in notices[1][1]
    assert A.endOfSubscriptionNotices({}) == []


def test_activate_without_plan_support_is_a_noop():
    assert A.activateStandingSubscriptions(object()) == {"restored": [], "expired": [], "lapsed": [], "renewed": [], "failed": []}


def test_activate_delegates_with_charge():
    mgr = MagicMock()
    mgr.restoreStandingSubscriptions.return_value = {"restored": [(1, "X")], "expired": [], "lapsed": []}
    assert A.activateStandingSubscriptions(mgr)["restored"] == [(1, "X")]
    mgr.restoreStandingSubscriptions.assert_called_once_with(charge=True)


def test_first_charge_day_is_a_ymd_string():
    import re
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", A.firstChargeDay())


def test_package_refused_on_old_pkdevtools():
    class Old:  # no subscribeToScan
        pass
    assert A.subscribeUser(Old(), 1, "X_12_23", plan=A.ALL_1M) == (A.ERROR, 0)


@needs_plans
def test_monthly_package_charges_fixed_price_and_survives_daily_reset(db, fresh_plan_schema):
    fund(db, 7, 3000)
    status, bal = A.subscribeUser(db, 7, "X_12_23", plan=A.ALL_1M)
    assert status == A.SUBSCRIBED and bal == 1000  # 2000, not per scan
    assert db.usersForScannerJobId("ALL") == ["7"]
    db.resetScannerJobs()
    assert "ALL" in db.alertsForUser(7).scannerJobs  # kept for the term
    assert balance_of(db, 7) == 1000  # and not charged again
    assert db.standingSubscriptions(7)[0]["plan"] == A.ALL_1M


@needs_plans
def test_one_day_package_is_cleared_by_reset(db, fresh_plan_schema):
    fund(db, 7, 500)
    assert A.subscribeUser(db, 7, "X", plan=A.ALL_1D)[1] == 370
    db.resetScannerJobs()
    assert db.usersForScannerJobId("ALL") == []


@needs_plans
def test_package_covers_single_scans_without_a_second_charge(db, fresh_plan_schema):
    fund(db, 7, 3000)
    A.subscribeUser(db, 7, "X_12_23", plan=A.ALL_1W)
    # the package makes a single scan free, but it must still be chosen to receive its alerts
    assert A.subscribeUser(db, 7, "X_12_23")[0] == A.SUBSCRIBED
    assert A.subscribeUser(db, 7, "X_12_23")[0] == A.ALREADY_SUBSCRIBED
    assert A.subscribeUser(db, 7, "X_12_23", plan=A.ALL_1M)[0] == A.ALREADY_SUBSCRIBED
    assert balance_of(db, 7) == 2400


@needs_plans
def test_all_scans_holder_only_gets_the_scans_they_explicitly_chose(db, fresh_plan_schema, monkeypatch):
    fund(db, 7, 3000)
    fund(db, 8, 100)
    monkeypatch.setattr(A, "allScansCatalog", lambda: ["X_12_23", "P_1_2_14"])
    A.subscribeUser(db, 7, "x", plan=A.ALL_1W)
    assert A.activeScanOptions(db) == {}          # a package alone does not make the monitor run every scan
    A.subscribeUser(db, 7, "X_12_23")              # free under the package, explicitly chosen
    A.subscribeUser(db, 8, "X_12_9_2.5")
    assert set(A.activeScanOptions(db)) == {"X_12_23", "X_12_9_2.5"}
    sent = []
    got = A.notifySubscribers(db, "X_12_23", "hi", sender=lambda **kw: sent.append(kw["userID"]))
    assert got == ["7"] and sent == [7]            # user 8 only subscribed to another scan
    got = A.notifySubscribers(db, "X_12_9_2.5", "hi", sender=lambda **kw: None)
    assert got == ["8"]                            # user 7 did not choose this one


def test_end_notices_name_the_package():
    text = A.endOfSubscriptionNotices({"expired": [(1, "ALL")], "lapsed": []})[0][1]
    assert "all scans" in text


@needs_plans
def test_daily_plan_cleared_by_reset(db, fresh_plan_schema):
    fund(db, 8, 100)
    assert A.subscribeUser(db, 8, "X_12_23")[0] == A.SUBSCRIBED
    db.resetScannerJobs()
    assert "X_12_23" not in db.alertsForUser(8).scannerJobs


@needs_plans
def test_insufficient_balance_for_package_but_enough_for_a_scan(db, fresh_plan_schema):
    fund(db, 9, 100)
    status, bal = A.subscribeUser(db, 9, "X_12_23", plan=A.ALL_1M)
    assert status == A.INSUFFICIENT_BALANCE and bal == 100
    assert A.subscribeUser(db, 9, "X_12_23", plan=A.DAILY)[0] == A.SUBSCRIBED


@needs_plans
def test_credits_plan_is_dormant_after_reset_and_charged_at_open(db, fresh_plan_schema):
    fund(db, 10, 100)
    status, bal = A.subscribeUser(db, 10, "X_12_23", plan=A.CREDITS, chargedFor="2020-01-01")
    assert status == A.SUBSCRIBED and bal == 69
    add_alert(db, 10, "X_12_23", day="2020-01-01")  # the paid-for day had an alert, so its charge stands
    db.resetScannerJobs()
    assert balance_of(db, 10) == 69  # reset never charges
    outcome = A.activateStandingSubscriptions(db)
    assert (10, "X_12_23") in [tuple(x) for x in outcome["restored"]]
    assert balance_of(db, 10) == 38
    again = A.activateStandingSubscriptions(db)  # idempotent within a day
    assert balance_of(db, 10) == 38 and not again["lapsed"]


@needs_plans
def test_credits_plan_lapses_when_balance_runs_out(db, fresh_plan_schema):
    fund(db, 11, 40)
    assert A.subscribeUser(db, 11, "X_12_23", plan=A.CREDITS, chargedFor="2020-01-01")[0] == A.SUBSCRIBED
    add_alert(db, 11, "X_12_23", day="2020-01-01")
    db.resetScannerJobs()
    outcome = A.activateStandingSubscriptions(db)  # 9 left < 31
    assert (11, "X_12_23") in [tuple(x) for x in outcome["lapsed"]]
    assert "X_12_23" not in db.alertsForUser(11).scannerJobs
    assert db.standingSubscriptions(11) == []


@needs_plans
def test_cancelling_removes_standing_plan(db, fresh_plan_schema):
    fund(db, 12, 1000)
    A.subscribeUser(db, 12, "x", plan=A.ALL_1W)
    db.removeScannerJob(12, "ALL")
    assert db.standingSubscriptions(12) == []
    db.resetScannerJobs()
    assert "ALL" not in db.alertsForUser(12).scannerJobs


# ---------- owner-only test mode ----------

def _user(name):
    return SimpleNamespace(username=name, id=1)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(A, "isSubscriptionEnabled", lambda: True)


def test_owner_only_mode_allows_just_the_owner(enabled):
    assert A.subscriptionsAvailableTo(_user("Itsonlypk"), "Itsonlypk", ownerOnly=True)
    assert A.subscriptionsAvailableTo(_user("ITSONLYPK"), "itsonlypk", ownerOnly=True)  # case-insensitive
    assert not A.subscriptionsAvailableTo(_user("someoneelse"), "Itsonlypk", ownerOnly=True)
    assert not A.subscriptionsAvailableTo(_user(None), "Itsonlypk", ownerOnly=True)
    assert not A.subscriptionsAvailableTo(None, "Itsonlypk", ownerOnly=True)
    assert not A.subscriptionsAvailableTo(_user(""), "", ownerOnly=True)  # blank never matches blank


def test_config_switch_opens_subscriptions_to_everyone(enabled):
    assert A.subscriptionsAvailableTo(_user("someoneelse"), "Itsonlypk", ownerOnly=False)
    assert A.subscriptionsAvailableTo(_user(None), "Itsonlypk", ownerOnly=False)


def test_nobody_gets_subscriptions_when_the_feature_is_off(monkeypatch):
    monkeypatch.setattr(A, "isSubscriptionEnabled", lambda: False)
    assert not A.subscriptionsAvailableTo(_user("Itsonlypk"), "Itsonlypk", ownerOnly=True)
    assert not A.subscriptionsAvailableTo(_user("Itsonlypk"), "Itsonlypk", ownerOnly=False)


def test_owner_only_defaults_to_config_and_fails_closed(enabled, monkeypatch):
    from pkscreener.classes import ConfigManager
    monkeypatch.setattr(ConfigManager.tools(), "subscriptionsOwnerOnly", True, raising=False)
    assert A.subscriptionsOwnerOnly() is True
    assert not A.subscriptionsAvailableTo(_user("x"), "Itsonlypk")
    monkeypatch.setattr(ConfigManager.tools(), "subscriptionsOwnerOnly", False, raising=False)
    assert A.subscriptionsAvailableTo(_user("x"), "Itsonlypk")


def test_config_manager_defaults():
    from pkscreener.classes import ConfigManager
    cm = ConfigManager.tools()
    assert cm.subscriptionsOwnerOnly in (True, False) and cm.dbProvider in ("turso", "sqlite")


# ---------- auto-renew with any package ----------

@pytest.mark.parametrize("data,expected", [
    ("SUBRA1D_ALL", (A.ALL_1D, "ALL", True)),
    ("SUBRA1M_ALL", (A.ALL_1M, "ALL", True)),
    ("SUBRA1Y_ALL", (A.ALL_1Y, "ALL", True)),
    ("SUBA1M_ALL", (A.ALL_1M, "ALL", False)),
    ("SUB_X_12_23", (A.DAILY, "X_12_23", False)),
    ("SUBC_X_12_23", (A.CREDITS, "X_12_23", True)),  # one scan + auto-renew is the credits plan
    ("NAR_ALL", None),
])
def test_parse_subscribe_request_with_auto_renew(data, expected):
    assert A.parseSubscribeRequest(data) == expected


def test_all_scans_package_asks_about_renewal_in_a_follow_up():
    import re
    asks = [r[0]["callback_data"] for r in A.planButtons("X_12_23") if r[0]["callback_data"].startswith("SUBQ")]
    assert len(asks) == 5
    for data in asks:
        assert re.match(A.CALLBACK_PATTERN, data)
        plan, scan = A.parseRenewChoiceRequest(data)
        assert scan == "ALL" and plan in A.ALL_SCANS_PLANS
        once, renew = [r[0] for r in A.renewChoiceButtons(plan, scan)]
        assert A.parseSubscribeRequest(once["callback_data"]) == (plan, "ALL", False)
        assert A.parseSubscribeRequest(renew["callback_data"]) == (plan, "ALL", True)
        for b in (once, renew):
            assert re.match(A.CALLBACK_PATTERN, b["callback_data"]) and len(b["callback_data"].encode()) <= 64
            assert f"₹ {A.priceForScan('x', plan)}" in b["text"]
        assert "renew automatically" in A.renewChoiceText(plan, scan).lower()
    assert A.parseRenewChoiceRequest("SUBA1M_ALL") is None
    assert not re.match(A.CALLBACK_PATTERN, "NAR_ALL")


def test_otp_reply_text_mentions_auto_renew():
    text = A.autoRenewText()
    assert "Auto-renew" in text and "All_Scans" in text and "₹ 31" in text


def test_describe_and_notices_for_auto_renew():
    line = A.describePlan({"scannerId": "ALL", "plan": A.ALL_1M, "validUntil": "2027-01-23", "price": 2000, "autoRenew": True})
    assert "renews itself for ₹ 2000" in line
    assert "renews" not in A.describePlan({"scannerId": "ALL", "plan": A.ALL_1M, "validUntil": "2027-01-23", "price": 2000})
    (uid, text), = A.endOfSubscriptionNotices({"renewed": [(5, "ALL", 2000.0)]})
    assert uid == 5 and "renewed" in text and "2000" in text


def test_auto_renew_refused_on_old_pkdevtools():
    class Old:
        pass
    assert A.subscribeUser(Old(), 1, "X_12_23", plan=A.DAILY, autoRenew=True) == (A.ERROR, 0)


@needs_plans
def test_auto_renew_package_renews_when_validity_ends_and_stops_when_balance_is_short(db, fresh_plan_schema):
    if "autoRenew" not in DBManager.subscribeToScan.__code__.co_varnames:
        pytest.skip("installed PKDevTools predates auto-renew")
    from PKDevTools.classes.PKDateUtilities import PKDateUtilities
    fund(db, 3, 5000)
    assert A.subscribeUser(db, 3, "x", plan=A.ALL_1W, autoRenew=True) == (A.SUBSCRIBED, 4400)
    assert db.standingSubscriptions(3)[0]["autoRenew"] is True
    db.resetScannerJobs()
    day_after = PKDateUtilities.YmdStringFromDate(n=7)
    out = db.restoreStandingSubscriptions(today=day_after)
    assert out["renewed"] == [(3, "ALL", 600)] and balance_of(db, 3) == 3800
    db.execute_query("UPDATE alertsubscriptions SET balance = 100 WHERE userId = 3", commit=True)
    out = db.restoreStandingSubscriptions(today=PKDateUtilities.YmdStringFromDate(n=14))
    assert out["lapsed"] == [(3, "ALL")] and balance_of(db, 3) == 100


# ---------- reversal of charges that bought no alerts ----------

has_refunds = hasattr(DBManager, "cancelScanSubscription")
needs_refunds = pytest.mark.skipif(not has_refunds, reason="installed PKDevTools predates charge reversal")


def test_reversal_text_says_why_and_shows_balance_and_remaining_subscriptions():
    text = A.reversalText("cancelled", "X_12_23", 31, 100, ["P_1_2_14", "ALL"])
    assert "before any alert" in text and "₹ 31" in text and "₹ 100" in text
    assert "<b>P_1_2_14</b>" in text and "<b>all scans</b>" in text
    none = A.reversalText("no_alert_day", "ALL", 130, 500, [], day="2026-12-24")
    assert "2026-12-24" in none and "no active scan subscriptions" in none and "₹ 130" in none


def test_cancel_without_refund_support_just_unsubscribes():
    class Old:
        def removeScannerJob(self, uid, scan):
            return True
    out = A.cancelSubscription(Old(), 1, "x_12_23")
    assert out["removed"] is True and out["refunded"] == 0 and out["text"] == ""


@needs_refunds
def test_cancel_before_any_alert_returns_the_charge_with_a_message(db, fresh_plan_schema):
    fund(db, 1, 100)
    A.subscribeUser(db, 1, "X_12_23")
    out = A.cancelSubscription(db, 1, "X_12_23")
    assert out["refunded"] == 31 and balance_of(db, 1) == 100
    assert "reversed" in out["text"] and "₹ 100" in out["text"] and "no active scan subscriptions" in out["text"]


@needs_refunds
def test_cancel_after_an_alert_keeps_the_charge_and_sends_no_reversal_text(db, fresh_plan_schema):
    fund(db, 1, 100)
    A.subscribeUser(db, 1, "X_12_23")
    add_alert(db, 1, "X_12_23")
    out = A.cancelSubscription(db, 1, "X_12_23")
    assert out["removed"] and out["refunded"] == 0 and out["text"] == "" and balance_of(db, 1) == 69


@needs_refunds
def test_end_of_day_settlement_notifies_once_per_user_with_total_balance_and_remaining(db, fresh_plan_schema):
    fund(db, 1, 5000)
    A.subscribeUser(db, 1, "X_12_23")                     # no alert all day -> reversed
    A.subscribeUser(db, 1, "P_1_2_14")                    # same
    fund(db, 2, 600)
    A.subscribeUser(db, 2, "x", plan=A.ALL_1W)            # long package: kept, not reversed
    notices = dict(A.settleDayRefunds(db))
    assert set(notices) == {1}
    text = notices[1]
    assert "₹ 71" in text and "X_12_23" in text and "P_1_2_14" in text and "₹ 5000" in text
    assert "no active scan subscriptions" in text  # both were one-day passes
    assert balance_of(db, 1) == 5000 and balance_of(db, 2) == 0


@needs_refunds
def test_settlement_then_cancel_or_cancel_then_settlement_reverses_once(db, fresh_plan_schema):
    fund(db, 1, 100)
    fund(db, 2, 100)
    A.subscribeUser(db, 1, "X_12_23")
    A.subscribeUser(db, 2, "X_12_23")
    assert len(A.settleDayRefunds(db)) == 2
    assert A.cancelSubscription(db, 1, "X_12_23")["refunded"] == 0   # already reversed at the close
    assert A.cancelSubscription(db, 2, "X_12_23")["text"] == ""
    assert balance_of(db, 1) == balance_of(db, 2) == 100

    fund(db, 3, 100)
    A.subscribeUser(db, 3, "X_12_23")
    assert A.cancelSubscription(db, 3, "X_12_23")["refunded"] == 31
    assert A.settleDayRefunds(db) == [] and balance_of(db, 3) == 100


@needs_refunds
def test_settlement_keeps_a_package_credits_user_informed_of_what_remains(db, fresh_plan_schema):
    fund(db, 1, 200)
    A.subscribeUser(db, 1, "X_12_23", plan=A.CREDITS, chargedFor=A.firstChargeDay())
    ((uid, text),) = A.settleDayRefunds(db, today=A.firstChargeDay())
    assert uid == 1 and "<b>X_12_23</b>" in text and "Your remaining scan subscriptions: <b>X_12_23</b>" in text


def test_settlement_without_support_is_a_noop():
    assert A.settleDayRefunds(object()) == []


# ---------- /OTP reply: plan details are for the owner only ----------

def _otp(user, ownerOnly=True):
    return A.otpPlanDetails(user, "Itsonlypk", "All_Scans_1_Month (Expires on: 2027-01-23)", 1234.5,
                            "Subscribed to [ALL]", "<pre>plans</pre>", ownerOnly=ownerOnly)


def test_otp_plan_details_are_sent_to_the_owner_only(enabled):
    owner = _otp(_user("Itsonlypk"))
    assert "Subscription" in owner and "Expires on: 2027-01-23" in owner
    assert "Alerts balance" in owner and "1234.5" in owner and "<pre>plans</pre>" in owner
    for who in (_user("someoneelse"), _user(None), None):
        assert _otp(who) == ""  # no plan, expiry, balance or plan list


def test_otp_plan_details_open_to_all_when_the_switch_is_off(enabled):
    assert "Alerts balance" in _otp(_user("someoneelse"), ownerOnly=False)


def test_otp_plan_details_are_never_sent_when_subscriptions_are_disabled(monkeypatch):
    monkeypatch.setattr(A, "isSubscriptionEnabled", lambda: False)
    assert _otp(_user("Itsonlypk")) == "" and _otp(_user("Itsonlypk"), ownerOnly=False) == ""


def test_has_active_subscription_uses_db_once_per_minute():
    from unittest.mock import MagicMock
    A._activeUsersCache.update(at=0.0, users=set())
    db = MagicMock()
    job = MagicMock(scannerId="X_12_23", userIds=["42", "7"])
    db.scannerJobsWithActiveUsers.return_value = [job]
    assert A.hasActiveSubscription(db, 42, now=1000.0)
    assert not A.hasActiveSubscription(db, 99, now=1010.0)
    assert db.scannerJobsWithActiveUsers.call_count == 1
    A.hasActiveSubscription(db, 42, now=1100.0)
    assert db.scannerJobsWithActiveUsers.call_count == 2
    db.scannerJobsWithActiveUsers.side_effect = RuntimeError("db down")
    assert A.hasActiveSubscription(db, 42, now=2000.0) is False


# ---- the prompt under an alert message must offer auto-renew, not only a one-day plan ------------
def test_yes_subscribe_opens_the_once_or_renew_question_for_one_scan():
    rows = A.quickSubscribeButtons("P_1_1_12")
    assert rows == [[{"text": "Yes! Subscribe", "callback_data": "SUBQ_P_1_1_12"}]]
    assert re.match(A.CALLBACK_PATTERN, "SUBQ_P_1_1_12")            # the bot routes it
    choice = A.parseRenewChoiceRequest("SUBQ_P_1_1_12")
    assert choice == (A.DAILY, "P_1_1_12")                          # asks, does NOT subscribe yet
    assert A.parseSubscribeRequest("SUBQ_P_1_1_12") is None
    buttons = A.renewChoiceButtons(*choice)
    callbacks = [r[0]["callback_data"] for r in buttons]
    assert callbacks == ["SUB_P_1_1_12", "SUBC_P_1_1_12"]
    assert A.parseSubscribeRequest(callbacks[0]) == (A.DAILY, "P_1_1_12", False)      # just today
    assert A.parseSubscribeRequest(callbacks[1]) == (A.CREDITS, "P_1_1_12", True)     # stored as auto-renew
    assert "/day" in buttons[1][0]["text"] and all(len(c.encode()) <= 64 for c in callbacks)
    assert all(re.match(A.CALLBACK_PATTERN, c) for c in callbacks)


def test_the_all_scans_renew_question_is_unchanged():
    buttons = A.renewChoiceButtons(A.ALL_1M, A.ALL_SCANS_ID)
    assert [r[0]["callback_data"] for r in buttons] == ["SUBA1M_ALL", "SUBRA1M_ALL"]


def test_every_alert_message_prompt_uses_the_shared_yes_subscribe_button():
    """All four places that ask 'subscribe to this alert?' must use the shared helper; a hand-made
    'Yes! Subscribe' with callback SUB_ can only ever create a non-renewing one-day plan."""
    import pathlib
    root = pathlib.Path(A.__file__).resolve().parents[1]
    for path in root.rglob("*.py"):
        src = path.read_text(encoding="utf-8", errors="ignore")
        if path.name != "AlertSubscriptions.py":
            assert "Yes! Subscribe" not in src, path
    for name, uses in (("NotificationService.py", 2), ("TelegramNotifier.py", 1), ("MenuManager.py", 1)):
        assert (root / "classes" / name).read_text(encoding="utf-8").count("quickSubscribeButtons(scan_id)") == uses, name
