"""
Fast, offline checks that individual scan stages used by the predefined piped
scanners (P:1 and P:5) still return a match on data built to match them.

Each test runs the real StockScreener.screenStocks path on a seeded synthetic
OHLCV series with the parameters that the X: option string implies. A stage
passes when at least one stock (the synthetic one) is returned.

Covered: 11 daily stages that pass on the synthetic series below. Not covered:
stages that do not yet pass on any synthetic series (e.g. X:0:23, X:0:27,
X:12:27), stages 29 and 40 (need bid/ask or extra inputs), intraday stages
(i 1m / i 5m / i 15m), and index-list or F&O stages (X:0:0, X:14).
"""
import logging
import os
import sys
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pkscreener.classes.CandlePatterns import CandlePatterns
from pkscreener.classes.ConfigManager import tools
from pkscreener.classes.ScreeningStatistics import ScreeningStatistics
from pkscreener.classes.StockScreener import StockScreener


def _series(seed, drift, vol, spike, days=300):
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(drift, vol, days))
    volume = rng.integers(100000, 500000, days).astype(float)
    volume[-3:] *= spike
    return pd.DataFrame(
        {"open": close - 0.5, "high": close + 1.5, "low": close - 1.5,
         "close": close, "volume": volume},
        index=pd.date_range("2026-01-01", periods=days, freq="B"),
    )


# stage (as written in the X: option string) -> (scan id, parameters, series (seed, drift, vol, spike))
STAGES = {
    "X:0:17":     (17, {}, (0, 0.5, 0.5, 5.0)),
    "X:0:19":     (19, {}, (3, 0.5, 0.5, 1.0)),
    "X:0:31":     (31, {}, (0, 0.5, 0.5, 1.0)),
    "X:0:44":     (44, {}, (2, 0.5, 2.0, 5.0)),
    "X:0:6:6":    (6, {"reversalOption": 6}, (0, 0.5, 0.5, 1.0)),
    "X:0:7:7:1":  (7, {"respChartPattern": 7, "insideBarToLookback": 1}, (2, 0.5, 0.5, 1.0)),
    "X:0:9:2.5":  (9, {"volumeRatio": 2.5}, (0, 0.5, 0.5, 5.0)),
    "X:12:2":     (2, {}, (0, 0.5, 0.5, 5.0)),
    "X:12:31":    (31, {}, (0, 0.5, 0.5, 1.0)),
    "X:12:33:2":  (33, {"maLength": 2}, (0, 0.5, 0.5, 5.0)),
    "X:12:9:2.5": (9, {"volumeRatio": 2.5}, (0, 0.5, 0.5, 5.0)),
}


@pytest.fixture(scope="module")
def host():
    config = tools()
    h = MagicMock()
    h.configManager = config
    h.screener = ScreeningStatistics(config, logging.getLogger("PipedStageOutputs"), False)
    h.candlePatterns = CandlePatterns()
    h.fetcher = MagicMock()
    h.objectDictionaryPrimary = {}
    h.objectDictionarySecondary = {}
    return h


@pytest.fixture(scope="module")
def stock_screener():
    return StockScreener()


def _screen(stock_screener, host, stage):
    scan_id, params, (seed, drift, vol, spike) = STAGES[stage]
    args = dict(reversalOption=1, maLength=50, respChartPattern=6, insideBarToLookback=2,
                volumeRatio=2.5, daysForLowestVolume=20, minRSI=0, maxRSI=100)
    args.update(params)
    return stock_screener.screenStocks(
        f"X:0:{scan_id}:TEST:D:>", "X", "INDIA", scan_id,
        args["reversalOption"], args["maLength"], args["daysForLowestVolume"],
        args["minRSI"], args["maxRSI"], args["respChartPattern"], args["insideBarToLookback"],
        1, False, "TEST", False, False, args["volumeRatio"],
        testbuild=False, userArgs=None, backtestDuration=0,
        testData=_series(seed, drift, vol, spike), hostRef=host,
    )


@pytest.mark.parametrize("stage", sorted(STAGES))
def test_stage_returns_the_synthetic_stock(stage, stock_screener, host):
    result = _screen(stock_screener, host, stage)
    assert result is not None, f"{stage} no longer matches its designed series"
