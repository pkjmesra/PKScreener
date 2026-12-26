"""Unit tests for per-plan scan entitlements. The DB is a stub: no network, no database."""
from types import SimpleNamespace as NS

import pytest

import pkscreener.classes.ScanEntitlements as E
from PKDevTools.classes.PKDateUtilities import PKDateUtilities

TODAY = PKDateUtilities.currentDateTime().date()
YMD = lambda d: d.strftime("%Y-%m-%d")
FUTURE = YMD(TODAY.replace(year=TODAY.year + 1))
PAST = YMD(TODAY.replace(year=TODAY.year - 1))

REG, REG2, PIPED = "X_12_9_2.5", "X_12_7_1", "P_1_5_12"


class StubDB:
    def __init__(self, model="", valid="", jobs=()):
        self.user = NS(subscriptionmodel=model, otpvaliduntil=valid)
        self.jobs = list(jobs)
        self.broken = False

    def getUserByID(self, uid):
        if self.broken:
            raise RuntimeError("db down")
        return [self.user]

    def alertsForUser(self, uid):
        if self.broken:
            raise RuntimeError("db down")
        return NS(scannerJobs=self.jobs)


@pytest.mark.parametrize("scan,basic", [
    ("X_0_1", True), ("X_N", True), ("X_1_1", True), ("X_12_9_2.5", False),
    ("P_1_5_12", False), ("X_12_9>|X_0_1", False),
])
def test_basic_scans(scan, basic):
    assert E.isBasicScan(scan) is basic


def test_free_user_only_basic():
    db = StubDB()
    assert E.canRequestScan(db, 1, "X_0_1") == (True, E.ALLOWED)
    assert E.canRequestScan(db, 1, REG) == (False, E.NEED_SUBSCRIPTION)
    assert E.canRequestScan(db, 1, PIPED) == (False, E.NEED_SUBSCRIPTION)


def test_one_regular_scan_only_that_scan():
    db = StubDB(jobs=[REG])
    assert E.canRequestScan(db, 1, "x:12:9:2.5:D:D") == (True, E.ALLOWED)  # spelling variants
    assert E.canRequestScan(db, 1, REG2) == (False, E.OTHER_SCAN_ONLY)
    assert E.canRequestScan(db, 1, PIPED) == (False, E.OTHER_SCAN_ONLY)
    assert E.canRequestScan(db, 1, "X_0_1")[0]  # basic stays free


def test_one_piped_scan_only_that_scan():
    db = StubDB(jobs=[PIPED])
    assert E.canRequestScan(db, 1, PIPED)[0]
    assert not E.canRequestScan(db, 1, "P_1_6_12")[0]
    assert not E.canRequestScan(db, 1, REG)[0]


def test_all_scans_package_any_scan():
    db = StubDB(jobs=["ALL"])
    assert E.canRequestScan(db, 1, REG)[0] and E.canRequestScan(db, 1, PIPED)[0]


@pytest.mark.parametrize("model", ["130", "600", "2000", "11000", "22000"])
def test_all_scans_model_valid(model):
    assert E.canRequestScan(StubDB(model, FUTURE), 1, PIPED)[0]


def test_expired_or_small_model_gives_nothing_extra():
    assert not E.canRequestScan(StubDB("22000", PAST), 1, REG)[0]
    assert not E.canRequestScan(StubDB("31", FUTURE), 1, REG)[0]   # one-scan model never opens all scans
    assert not E.canRequestScan(StubDB("0", FUTURE), 1, REG)[0]
    assert not E.canRequestScan(StubDB("22000", ""), 1, REG)[0]


def test_db_failure_denies_paid_but_not_basic():
    db = StubDB(jobs=["ALL"])
    db.broken = True
    assert not E.canRequestScan(db, 1, REG)[0]
    assert E.canRequestScan(db, 1, "X_0_1")[0]


def test_single_scan_plan_holds_one_scan():
    assert E.canSubscribeToScan(StubDB(), 1, REG, "DAILY") == (True, E.ALLOWED)
    held = StubDB(jobs=[REG])
    assert E.canSubscribeToScan(held, 1, REG, "DAILY")[0]                      # same scan again: DB says already subscribed
    assert E.canSubscribeToScan(held, 1, REG2, "DAILY") == (False, E.ONE_SCAN_LIMIT)
    assert E.canSubscribeToScan(held, 1, PIPED, "CREDITS") == (False, E.ONE_SCAN_LIMIT)


def test_all_scans_holder_and_packages_unrestricted():
    assert E.canSubscribeToScan(StubDB(jobs=["ALL", REG]), 1, REG2, "DAILY")[0]
    assert E.canSubscribeToScan(StubDB("2000", FUTURE), 1, PIPED, "DAILY")[0]
    assert E.canSubscribeToScan(StubDB(jobs=[REG]), 1, "ALL", "ALL_1W")[0]


def test_denial_text_mentions_scan():
    assert "X_12_9_2.5" in E.denialText(E.OTHER_SCAN_ONLY, REG)
    assert "piped" in E.denialText(E.ONE_SCAN_LIMIT, PIPED)
    assert E.denialText("unknown") == ""
