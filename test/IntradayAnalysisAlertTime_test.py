"""Offline tests: per-scan alert time, worked/not-worked outcome, historical-day helpers."""
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pandas as pd
import pytest

from pkscreener.classes.PKMarketOpenCloseAnalyser import PKMarketOpenCloseAnalyser as A
from pkscreener.classes.AssetsManager import PKAssetsManager

IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture(autouse=True)
def reset():
    A.setAnalysisDate(None)
    A._alertRowsCache.clear()
    yield
    A.setAnalysisDate(None)
    A._alertRowsCache.clear()


@pytest.mark.parametrize("alert,high,eod,expected", [
    (100, 103, 102, (True, True, "WORKED")),
    (100, 103, 99, (True, False, "PARTIAL")),
    (100, 100, 98, (False, False, "NOT WORKED")),
    (100, 101, 100, (True, False, "PARTIAL")),  # close equal to the alert price did not work
])
def test_classify_outcome(alert, high, eod, expected):
    assert A.classifyOutcome(alert, high, eod) == expected


def test_alert_time_comes_from_the_log_else_none():
    rows = [{"category": "X_12_9", "title": "t", "generatedAt": "2026-12-31T10:12:00+05:30", "sentAt": None}]
    A.setAnalysisDate("2026-12-31")
    A._alertRowsCache["2026-12-31"] = rows
    assert A.alertTimeForScan("C:12:9:").strftime("%H:%M") == "10:12"
    assert A.alertTimeForScan("X:12:1") is None


def test_simulation_for_scan_uses_alert_time_and_falls_back_to_default():
    default = ({"D": 1}, {"D": 2})
    with patch.object(A, "alertTimeForScan", return_value=None):
        assert A.simulationForScan("X_1", [], default) == ({"D": 1}, {"D": 2}, None)
    when = datetime(2027, 1, 4, 10, 12, tzinfo=IST)
    with patch.object(A, "alertTimeForScan", return_value=when), \
         patch.object(A, "getStockDataForSimulation", return_value=({"U": 1}, {"E": 1})) as sim:
        assert A.simulationForScan("X_1", ["S"], default) == ({"U": 1}, {"E": 1}, when)
        sim.assert_called_once_with(sliceWindowDatetime=when, listStockCodes=["S"])
    with patch.object(A, "alertTimeForScan", return_value=when), \
         patch.object(A, "getStockDataForSimulation", return_value=({}, {})):
        assert A.simulationForScan("X_1", [], default) == ({"D": 1}, {"D": 2}, None)


def test_different_alert_time_never_reuses_another_scans_simulation():
    A.updatedCandleData, A.allDailyCandles, A.allIntradayCandles = {"old": 1}, {"old": 1}, {"old": 1}
    A.simulationCacheKey = "t1"
    with patch.object(A, "ensureIntradayStockDataExists", return_value=(False, "i", {})), \
         patch.object(A, "ensureDailyStockDataExists", return_value=(False, "d", {})):
        updated, daily = A.getStockDataForSimulation(sliceWindowDatetime="t2")
    assert not updated and not daily  # stale candles were dropped, nothing new available


def test_analysis_date_validation_and_truncation():
    with pytest.raises(ValueError):
        A.setAnalysisDate("2999-01-01")
    with pytest.raises(ValueError):
        A.setAnalysisDate("2026-12-26")  # Saturday
    with pytest.raises(ValueError):
        A.setAnalysisDate("not-a-date")
    assert A.setAnalysisDate("2026-12-31") == "2026-12-31"
    assert PKAssetsManager.analysisDate == "2026-12-31"
    candles = {"TCS": {"columns": ["close"], "data": [[1], [2], [3]],
                       "index": ["2026-12-29", "2026-12-30", "2026-12-31"]}}
    cut = A._truncateDailyToDate(candles, "2026-12-30")
    assert cut["TCS"]["data"] == [[1], [2]] and len(cut["TCS"]["index"]) == 2
    assert A._truncateDailyToDate(candles, "2026-12-28") == {}  # symbol had no candle that early
    assert A.setAnalysisDate(None) is None and PKAssetsManager.analysisDate is None
