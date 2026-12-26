"""The free scans of the day: pure, deterministic, no network or database."""
import datetime
from unittest.mock import MagicMock

from pkscreener.classes import FreeScanOfTheDay as F
from pkscreener.classes import ScanEntitlements as E
from pkscreener.classes import TelegramUI

DAY = datetime.date(2026, 12, 26)


def _days(n, start=DAY):
    return [start + datetime.timedelta(days=i) for i in range(n)]


def test_one_regular_and_one_piped_scan_from_the_right_series_every_day_of_the_week():
    for day in _days(400):                                   # every weekday, weekend and holiday alike
        regular, piped = F.todays(day)
        assert regular.split("_")[:2] in (["X", "1"], ["X", "12"], ["X", "14"]) and regular in F.regular_pool()
        assert piped.startswith("P_1_") and piped in F.piped_pool()
        assert regular.split("_")[2] not in F.SUBMENU_SCANS


def test_the_pick_is_stable_for_the_day_and_differs_from_the_day_before():
    assert F.todays(DAY) == F.todays(DAY) == F.todays(datetime.datetime(2026, 12, 26, 23, 59))
    for day in _days(400):
        today, before = F.todays(day), F.todays(day - datetime.timedelta(days=1))
        assert today[0] != before[0] and today[1] != before[1]
    assert len({F.todays(d) for d in _days(60)}) > 40        # it really varies


def test_is_free_scan_matches_requests_with_parameters_and_any_index_for_the_piped_pick():
    regular, piped = F.todays(DAY)
    assert F.isFreeScan(regular, DAY) and F.isFreeScan(regular.replace("_", ":"), DAY)
    assert F.isFreeScan(f"{regular}_30_70", DAY)
    assert F.isFreeScan(piped, DAY) and F.isFreeScan(piped.rsplit("_", 1)[0] + "_1", DAY)
    other = next(s for s in F.regular_pool() if s != regular and not regular.startswith(s))
    assert not F.isFreeScan(other, DAY) and not F.isFreeScan("", DAY) and not F.isFreeScan(None, DAY)
    assert not F.isFreeScan(regular + "9", DAY)              # X_12_5 does not free X_12_50


def test_entitlements_let_a_free_user_run_todays_free_scans_only(monkeypatch):
    db = MagicMock()
    db.getUserByID.return_value = []
    db.alertsForUser.return_value = None
    regular, piped = F.todays(DAY)
    assert E.canRequestScan(db, 1, regular, today=DAY) == (True, E.ALLOWED)
    assert E.canRequestScan(db, 1, piped, today=DAY) == (True, E.ALLOWED)
    premium = next(s for s in F.piped_pool() if s != piped)
    allowed, reason = E.canRequestScan(db, 1, premium, today=DAY)
    assert not allowed and reason == E.NEED_SUBSCRIPTION
    # tomorrow the same scan is premium again (X_0 / X_N / X_1_ basics are free on every day anyway)
    tomorrow = DAY + datetime.timedelta(days=1)
    gone = next(s for s in (regular, piped) if not F.isFreeScan(s, tomorrow))
    assert E.canRequestScan(db, 1, gone, today=tomorrow)[0] is False


def test_message_names_the_scans_and_is_shown_on_start_and_otp_cards():
    text = F.message_html(DAY)
    regular, piped = F.todays(DAY)
    assert f"/{regular}" in text and f"/{piped}" in text and "26 Dec 2026" in text and "Free scans of the day" in text
    start = TelegramUI.welcome_card("Asha", [("/X", "Scanners")], free_scan_html=text)
    assert "Free scans of the day" in start
    assert "Free scans of the day" not in TelegramUI.welcome_card("Asha", [("/X", "Scanners")])
    otp = TelegramUI.otp_card(1, 1234, "", free_scan_html=text)
    assert "Free scans of the day" in otp and "1234" in otp
    assert "Free scans" not in TelegramUI.otp_card(1, 1234, "")


def test_bot_tells_only_free_plan_users_and_only_while_subscriptions_are_on(monkeypatch):
    import pkscreener.pkscreenerbot as bot
    monkeypatch.setattr(bot.PKEnvironment, "SUBSCRIPTION_ENABLED", "1", raising=False)
    monkeypatch.setattr(bot, "PKEnvironment", lambda: MagicMock(SUBSCRIPTION_ENABLED="1"))
    assert "Free scans of the day" in bot.freeScanNotice(True)
    assert bot.freeScanNotice(False) == ""                    # a paying user is not told
    monkeypatch.setattr(bot, "PKEnvironment", lambda: MagicMock(SUBSCRIPTION_ENABLED="0"))
    assert bot.freeScanNotice(True) == ""                     # subscriptions off: everything is free anyway
