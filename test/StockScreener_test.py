"""
    The MIT License (MIT)

    Copyright (c) 2023 pkjmesra

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

"""
import pytest
import logging
import pandas as pd
from unittest.mock import MagicMock, patch

from pkscreener.classes.StockScreener import StockScreener


def test_five_minute_scan_resamples_cached_one_minute_ohlcv():
    screener = StockScreener.__new__(StockScreener)
    config = MagicMock()
    config.candleDurationInt = 5
    config.candleDurationFrequency = "m"
    config.effectiveDaysToLookback = 20
    screener.configManager = config
    processor = MagicMock()
    processor.preprocessData.side_effect = lambda data, **kwargs: (data, data)
    index = pd.date_range("2026-01-02 09:15", periods=10, freq="min")
    close = pd.Series(range(100, 110), index=index, dtype=float)
    one_minute = pd.DataFrame(
        {
            "open": close - 0.5,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": 1,
        },
        index=index,
    )

    _, _, five_minute = screener.getCleanedDataForDuration(
        0, False, {}, {}, config, processor, one_minute
    )

    assert len(five_minute) == 2
    assert five_minute.index.is_monotonic_decreasing
    assert five_minute.iloc[0]["open"] == 104.5
    assert five_minute.iloc[0]["high"] == 110
    assert five_minute.iloc[0]["low"] == 104
    assert five_minute.iloc[0]["close"] == 109
    assert five_minute.iloc[0]["volume"] == 5
    assert five_minute.iloc[-1]["open"] == 99.5
    assert five_minute.iloc[-1]["high"] == 105
    assert five_minute.iloc[-1]["low"] == 99
    assert five_minute.iloc[-1]["close"] == 104
    assert five_minute.iloc[-1]["volume"] == 5


@pytest.fixture
def stock_consumer():
    return StockScreener()

