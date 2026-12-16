from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from PKDevTools.classes.log import default_logger

from pkscreener.classes.AssetsManager import PKAssetsManager
from pkscreener.classes.ScreeningStatistics import ScreeningStatistics


MARKET_DATE = datetime(2025, 1, 2, 10, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))


@pytest.fixture
def market_time(monkeypatch):
    date_utilities = "PKDevTools.classes.PKDateUtilities.PKDateUtilities"
    monkeypatch.setattr(f"{date_utilities}.isTradingTime", lambda: True)
    monkeypatch.setattr(f"{date_utilities}.wasTradedOn", lambda: True)
    monkeypatch.setattr(f"{date_utilities}.isTodayHoliday", lambda: (False, None))
    monkeypatch.setattr(
        f"{date_utilities}.currentDateTime", lambda: MARKET_DATE
    )


def test_tick_data_fills_today_for_stocks_missing_from_pickle(market_time):
    ticks = {
        "1": {
            "trading_symbol": "RELIANCE",
            "ohlcv": {
                "open": 100,
                "high": 105,
                "low": 99,
                "close": 103,
                "volume": 5000,
                "timestamp": "2025-01-02T10:15:00+05:30",
            },
        }
    }
    stock_data = {
        "RELIANCE": {
            "data": [[90, 95, 89, 94, 4000, 94]],
            "index": ["2025-01-01T15:30:00+05:30"],
            "columns": ["open", "high", "low", "close", "volume", "Adj Close"],
        },
        "NO_TICK": {
            "data": [[50, 55, 49, 54, 1000]],
            "index": ["2025-01-01T15:30:00+05:30"],
            "columns": ["open", "high", "low", "close", "volume"],
        },
    }
    response = MagicMock(status_code=200)
    response.json.return_value = ticks
    with patch("requests.get", return_value=response) as get_ticks:
        result = PKAssetsManager._apply_fresh_ticks_to_data(stock_data)

    get_ticks.assert_called_once()
    assert result["RELIANCE"]["index"][-1].startswith("2025-01-02")
    assert result["RELIANCE"]["data"][-1] == [100.0, 105.0, 99.0, 103.0, 5000, 103.0]
    assert len(result["NO_TICK"]["data"]) == 1


def test_tick_data_is_not_fetched_when_pickle_has_today_for_all_requested_stocks(market_time):
    stock_data = {
        "RELIANCE": {
            "data": [[100, 105, 99, 103, 5000]],
            "index": ["2025-01-02T10:00:00+05:30"],
            "columns": ["open", "high", "low", "close", "volume"],
        }
    }
    with patch("requests.get") as get_ticks:
        result = PKAssetsManager._apply_fresh_ticks_to_data(stock_data)

    get_ticks.assert_not_called()
    assert result == stock_data


def test_volume_ratio_uses_previous_seven_trading_sessions():
    dates = pd.date_range("2025-01-01", periods=8, freq="D")[::-1]
    data = pd.DataFrame(
        {
            "volume": [700] + [100] * 7,
            "VolMA": [9999] * 8,
        },
        index=dates,
    )
    screen_result = {}
    save_result = {}
    screener = ScreeningStatistics(MagicMock(), default_logger())

    result = screener.validateVolume(
        data, screen_result, save_result, volumeRatio=2.5, minVolume=100
    )

    assert result == (True, True)
    assert screen_result["volume"] == 7.0
    assert save_result["volume"] == 7.0


def test_volume_ratio_uses_session_totals_for_intraday_candles():
    dates = pd.date_range("2025-01-01", periods=8, freq="D")[::-1]
    index = [date for session in dates for date in (session + pd.Timedelta(hours=10), session + pd.Timedelta(hours=11))]
    data = pd.DataFrame(
        {"volume": [50] * len(index), "VolMA": [9999] * len(index)},
        index=index,
    )
    screen_result = {}
    save_result = {}
    screener = ScreeningStatistics(MagicMock(), default_logger())

    result = screener.validateVolume(
        data, screen_result, save_result, volumeRatio=1, minVolume=100
    )

    assert result == (True, True)
    assert save_result["volume"] == 1.0
