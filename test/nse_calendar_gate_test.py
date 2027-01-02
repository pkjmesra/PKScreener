"""Offline regression tests: pkscreenerbot's market-day gate reads nse-holidays.json and refuses weekends.

The clock and the calendar download are mocked, so nothing touches the network.
"""
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

import pkscreener.pkscreenerbot as bot

SAT_1030 = datetime(2027, 1, 2, 10, 30)  # Saturday, IST (the day the ticks bot started outside market days)
SUN_1030 = datetime(2027, 1, 3, 10, 30)
TUE_1030 = datetime(2027, 1, 5, 10, 30)
TUE_2000 = datetime(2027, 1, 5, 20, 0)


def calendar(*entries, listName="CM"):
    return {listName: list(entries)}


def holiday(date):
    return {"tradingDate": date, "description": "Holiday", "morning_session": None, "evening_session": None}


def special(date):
    return {"tradingDate": date, "description": "Special session", "morning_session": "18:00-18:45", "evening_session": None}


class FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


def fake_clock(now):
    """Stands in for PKDateUtilities.currentDateTime, including its simulate=True window times."""
    def _clock(simulate=False, hour=None, minute=None, **_):
        if simulate:
            return now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return now
    return _clock


@pytest.fixture(autouse=True)
def _fresh_calendar_cache():
    bot._nseCalendarCache.update(data=None, fetchedAt=0.0, failedAt=None)
    yield
    bot._nseCalendarCache.update(data=None, fetchedAt=0.0, failedAt=None)


def run_with(now, payload=None, error=None, fn=None):
    """Run fn() with the clock set to ``now`` and the calendar download answered by payload or error."""
    with patch.object(bot.PKDateUtilities, "currentDateTime", side_effect=fake_clock(now)), \
         patch.object(bot.requests, "get") as get:
        if error is not None:
            get.side_effect = error
        else:
            get.return_value = FakeResponse(payload if payload is not None else {"CM": []})
        return fn(), get.call_count


# ---- isNseTradingDay -------------------------------------------------------------------------

def test_saturday_is_not_a_trading_day_when_the_calendar_lists_nothing():
    assert run_with(SAT_1030, fn=lambda: bot.isNseTradingDay(SAT_1030)) == (False, 1)


def test_sunday_is_not_a_trading_day():
    assert run_with(SUN_1030, fn=lambda: bot.isNseTradingDay(SUN_1030))[0] is False


def test_regular_weekday_is_a_trading_day():
    assert run_with(TUE_1030, fn=lambda: bot.isNseTradingDay(TUE_1030))[0] is True


def test_weekday_holiday_is_not_a_trading_day():
    payload = calendar(holiday("05-Jan-2027"))
    assert run_with(TUE_1030, payload, fn=lambda: bot.isNseTradingDay(TUE_1030))[0] is False


def test_listed_weekend_special_session_is_a_trading_day():
    payload = calendar(special("02-Jan-2027"))
    assert run_with(SAT_1030, payload, fn=lambda: bot.isNseTradingDay(SAT_1030))[0] is True


def test_listed_weekend_holiday_without_session_is_not_a_trading_day():
    payload = calendar(holiday("02-Jan-2027"))
    assert run_with(SAT_1030, payload, fn=lambda: bot.isNseTradingDay(SAT_1030))[0] is False


def test_special_session_in_a_year_list_is_found():
    payload = calendar(special("02-Jan-2027"), listName="CM2027")
    assert run_with(SAT_1030, payload, fn=lambda: bot.isNseTradingDay(SAT_1030))[0] is True


def test_unreadable_calendar_keeps_weekdays_open_and_weekends_closed():
    assert run_with(TUE_1030, error=OSError("offline"), fn=lambda: bot.isNseTradingDay(TUE_1030))[0] is True
    bot._nseCalendarCache.update(failedAt=None)
    assert run_with(SAT_1030, error=OSError("offline"), fn=lambda: bot.isNseTradingDay(SAT_1030))[0] is False


def test_calendar_is_downloaded_once_and_reused():
    def twice():
        bot.isNseTradingDay(TUE_1030)
        return bot.isNseTradingDay(TUE_1030)
    assert run_with(TUE_1030, fn=twice) == (True, 1)


def test_failed_download_is_not_retried_on_every_call():
    def twice():
        bot.isNseTradingDay(TUE_1030)
        return bot.isNseTradingDay(TUE_1030)
    assert run_with(TUE_1030, error=OSError("offline"), fn=twice) == (True, 1)


# ---- the gates the bot uses ------------------------------------------------------------------

def test_is_in_market_hours_is_false_on_saturday_inside_the_window():
    """Regression: isInMarketHours() returned True on Saturday 10:30 when only holidays were checked."""
    assert run_with(SAT_1030, fn=bot.isInMarketHours) == (False, 1)


def test_is_in_market_hours_is_true_on_a_weekday_inside_the_window():
    assert run_with(TUE_1030, fn=bot.isInMarketHours)[0] is True


def test_is_in_market_hours_does_not_read_the_calendar_outside_the_window():
    assert run_with(TUE_2000, fn=bot.isInMarketHours) == (False, 0)


def test_special_weekend_session_opens_the_market_hours_gate():
    payload = calendar(special("02-Jan-2027"))
    assert run_with(SAT_1030, payload, fn=bot.isInMarketHours)[0] is True


def test_subscription_window_is_closed_on_saturday():
    assert run_with(SAT_1030, fn=bot.inSubscriptionWindow)[0] is False


def test_subscription_window_is_open_on_a_weekday():
    assert run_with(TUE_1030, fn=bot.inSubscriptionWindow)[0] is True


def test_intraday_monitor_button_is_refused_on_saturday():
    """canUseIntradayMonitor: a non-owner gets no monitor on a weekend unless the calendar lists a session."""
    user = MagicMock(username="someone", id=42)
    with patch.object(bot.PKDateUtilities, "currentDateTime", side_effect=fake_clock(SAT_1030)), \
         patch.object(bot.requests, "get") as get, \
         patch.object(bot, "alertSubscriptionsAvailable", return_value=True), \
         patch.object(bot, "DBManager", MagicMock()), \
         patch.object(bot.PKDateUtilities, "isTradingTime", return_value=True), \
         patch.object(bot.AlertSubs, "hasActiveSubscription", return_value=True):
        get.return_value = FakeResponse({"CM": []})
        assert bot.canUseIntradayMonitor(user) is False
