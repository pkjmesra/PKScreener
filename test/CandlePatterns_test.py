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
import warnings
from unittest.mock import patch

warnings.simplefilter("ignore", DeprecationWarning)
warnings.simplefilter("ignore", FutureWarning)
import pandas as pd
import numpy as np
import pytest

from pkscreener.classes import Pktalib
from pkscreener.classes.CandlePatterns import CandlePatterns


@pytest.fixture
def candle_patterns():
    return CandlePatterns()


def prepData():
    ohlc = {
        "open": [1, 2, 3, 4],
        "high": [5, 6, 7, 8],
        "low": [9, 10, 11, 12],
        "close": [13, 14, 15, 16],
    }
    df = pd.DataFrame(ohlc, columns=ohlc.keys())
    return df


def prepPatch(keyCandle):
    cdls = [
        "CDLDOJI",
        "CDLMORNINGSTAR",
        "CDLMORNINGDOJISTAR",
        "CDLEVENINGSTAR",
        "CDLEVENINGDOJISTAR",
        "CDLLADDERBOTTOM",
        "CDL3LINESTRIKE",
        "CDL3BLACKCROWS",
        "CDL3INSIDE",
        "CDL3OUTSIDE",
        "CDL3WHITESOLDIERS",
        "CDLHARAMI",
        "CDLHARAMICROSS",
        "CDLMARUBOZU",
        "CDLHANGINGMAN",
        "CDLHAMMER",
        "CDLINVERTEDHAMMER",
        "CDLSHOOTINGSTAR",
        "CDLDRAGONFLYDOJI",
        "CDLGRAVESTONEDOJI",
        "CDLENGULFING",
        "CDLCUPANDHANDLE",
    ]
    cdl_obj = None
    for cdl in cdls:
        if cdl != keyCandle:
            patch.object(Pktalib.pktalib, cdl, autospec=getattr(Pktalib.pktalib, cdl))
        else:
            cdl_obj = patch.object(
                Pktalib.pktalib, keyCandle, autospec=getattr(Pktalib.pktalib, keyCandle)
            )
    return cdl_obj


def test_findPattern_positive(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    assert candle_patterns.findPattern(df, dict, saveDict) is False
    assert dict["Pattern"] == ""
    assert saveDict["Pattern"] == ""


def test_findPattern_doji(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLDOJI") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
        assert "\033[32mDoji\033[0m" in dict["Pattern"]
        assert "Doji" in saveDict["Pattern"]

def test_findPattern_doji_with_existing_pattern(candle_patterns):
    dict = {"Pattern":"Existing"}
    saveDict = {"Pattern":"Existing"}
    df = prepData()
    with prepPatch("CDLDOJI") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
        assert "Existing, \033[32mDoji\033[0m" in dict["Pattern"]
        assert "Existing, Doji" in saveDict["Pattern"]

def test_findPattern_morning_star(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLMORNINGSTAR") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[32mMorning Star\033[0m" in dict["Pattern"]
    assert "Morning Star" in saveDict["Pattern"]

def test_findPattern_cupNhandle(candle_patterns):
    dict = {}
    saveDict = {}
    df = pd.DataFrame({
            "open": np.random.rand(1000) * 100,
            "high": np.random.rand(1000) * 100,
            "low": np.random.rand(1000) * 100,
            "close": np.random.rand(1000) * 100,
            "volume": np.random.randint(1, 1000, size=1000),
            'Date': pd.date_range(start='2023-01-01', periods=1000)
        })
    df.set_index('Date', inplace=True)
    with prepPatch("CDLCUPANDHANDLE") as cdl_obj:
        cdl_obj.return_value = True
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[32mCup and Handle\033[0m" in dict["Pattern"]
    assert "Cup and Handle" in saveDict["Pattern"]

def test_findPattern_morning_dojistar(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLMORNINGDOJISTAR") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[32mMorning Doji Star\033[0m" in dict["Pattern"]
    assert "Morning Doji Star" in saveDict["Pattern"]


def test_findPattern_evening_star(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLEVENINGSTAR") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[31mEvening Star\033[0m" in dict["Pattern"]
    assert "Evening Star" in saveDict["Pattern"]

def test_findPattern_evening_doji_star(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLEVENINGDOJISTAR") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[31mEvening Doji Star\033[0m" in dict["Pattern"]
    assert "Evening Doji Star" in saveDict["Pattern"]

def test_findPattern_ladder_bottom_bullish(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLLADDERBOTTOM") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[32mBullish Ladder Bottom\033[0m" in dict["Pattern"]
    assert "Bullish Ladder Bottom" in saveDict["Pattern"]


def test_findPattern_ladder_bottom_bearish(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLLADDERBOTTOM") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[31mBearish Ladder Bottom\033[0m" in dict["Pattern"]
    assert "Bearish Ladder Bottom" in saveDict["Pattern"]


def test_findPattern_3_line_strike_bullish(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3LINESTRIKE") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert "\033[32m3 Line Strike\033[0m" in dict["Pattern"]
    assert "3 Line Strike" in saveDict["Pattern"]


def test_findPattern_3_line_strike_bearish(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3LINESTRIKE") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31m3 Line Strike\033[0m"
    assert saveDict["Pattern"] == "3 Line Strike"


def test_findPattern_3_black_crows(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3BLACKCROWS") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31m3 Black Crows\033[0m"
    assert saveDict["Pattern"] == "3 Black Crows"


def test_findPattern_3_inside_up(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3INSIDE") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32m3 Inside Up\033[0m"
    assert saveDict["Pattern"] == "3 Inside Up"


def test_findPattern_3_inside_down(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3INSIDE") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31m3 Inside Down\033[0m"
    assert saveDict["Pattern"] == "3 Inside Down"


def test_findPattern_3_outside_up(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3OUTSIDE") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32m3 Outside Up\033[0m"
    assert saveDict["Pattern"] == "3 Outside Up"


def test_findPattern_3_outside_down(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3OUTSIDE") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31m3 Outside Down\033[0m"
    assert saveDict["Pattern"] == "3 Outside Down"


def test_findPattern_3_white_soldiers(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDL3WHITESOLDIERS") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32m3 White Soldiers\033[0m"
    assert saveDict["Pattern"] == "3 White Soldiers"


def test_findPattern_bullish_harami(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLHARAMI") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32mBullish Harami\033[0m"
    assert saveDict["Pattern"] == "Bullish Harami"


def test_findPattern_bearish_harami(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLHARAMI") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31mBearish Harami\033[0m"
    assert saveDict["Pattern"] == "Bearish Harami"


def test_findPattern_bullish_harami_cross(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLHARAMICROSS") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32mBullish Harami Cross\033[0m"
    assert saveDict["Pattern"] == "Bullish Harami Cross"


def test_findPattern_bearish_harami_cross(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLHARAMICROSS") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31mBearish Harami Cross\033[0m"
    assert saveDict["Pattern"] == "Bearish Harami Cross"


def test_findPattern_bullish_marubozu(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLMARUBOZU") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32mBullish Marubozu\033[0m"
    assert saveDict["Pattern"] == "Bullish Marubozu"


def test_findPattern_bearish_marubozu(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLMARUBOZU") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31mBearish Marubozu\033[0m"
    assert saveDict["Pattern"] == "Bearish Marubozu"


def test_findPattern_hanging_man(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLHANGINGMAN") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31mHanging Man\033[0m"
    assert saveDict["Pattern"] == "Hanging Man"


def test_findPattern_hammer(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLHAMMER") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32mHammer\033[0m"
    assert saveDict["Pattern"] == "Hammer"


def test_findPattern_inverted_hammer(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLINVERTEDHAMMER") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32mInverted Hammer\033[0m"
    assert saveDict["Pattern"] == "Inverted Hammer"


def test_findPattern_shooting_star(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLSHOOTINGSTAR") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31mShooting Star\033[0m"
    assert saveDict["Pattern"] == "Shooting Star"


def test_findPattern_dragonfly_doji(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLDRAGONFLYDOJI") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32mDragonfly Doji\033[0m"
    assert saveDict["Pattern"] == "Dragonfly Doji"


def test_findPattern_gravestone_doji(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLGRAVESTONEDOJI") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31mGravestone Doji\033[0m"
    assert saveDict["Pattern"] == "Gravestone Doji"


def test_findPattern_bullish_engulfing(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLENGULFING") as cdl_obj:
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[32mBullish Engulfing\033[0m"
    assert saveDict["Pattern"] == "Bullish Engulfing"


def test_findPattern_bearish_engulfing(candle_patterns):
    dict = {}
    saveDict = {}
    df = prepData()
    with prepPatch("CDLENGULFING") as cdl_obj:
        df.loc[3, "close"] = -1
        cdl_obj.return_value = df.tail(1).squeeze()
        assert candle_patterns.findPattern(df, dict, saveDict) is True
    assert dict["Pattern"] == "\033[31mBearish Engulfing\033[0m"
    assert saveDict["Pattern"] == "Bearish Engulfing"


@pytest.mark.parametrize("last, pattern", [
    ((110.0, 111.0, 109.0, 110.02), "Doji"),
    ((110.0, 114.0, 110.0, 114.0), "Bullish Marubozu"),
    ((105.0, 105.6, 101.0, 105.5), "Hammer"),
])
def test_findPattern_on_prices(candle_patterns, last, pattern):
    # Not mocked: TA-Lib needs the earlier candles to tell what is a doji, a long body or a long shadow.
    close = [130.0 - i for i in range(21)]
    rows = [(c + 1, c + 1.5, c - 0.5, c) for c in close] + [last]
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])[::-1]  # latest first
    saveDict = {}
    assert candle_patterns.findPattern(df, {}, saveDict) is True
    assert pattern in saveDict["Pattern"].split(", ")


def test_findPattern_uses_full_history():
    close = [130.0 - i for i in range(21)]
    rows = [(c + 1, c + 1.5, c - 0.5, c) for c in close] + [(105.0, 105.6, 101.0, 105.5)]
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])[::-1]
    saveDict = {}
    CandlePatterns().findPattern(df.head(5), {}, saveDict, fullData=df)
    assert "Hammer" in saveDict["Pattern"].split(", ")


def test_reversal_is_found_after_another_pattern():
    # A full-bodied engulfing candle is a marubozu too, and that one is listed first.
    rows = [(100.0, 101.0, 99.0, 99.8)] * 20 + [(100.0, 100.5, 99.0, 99.5), (99.0, 104.0, 99.0, 104.0)]
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])[::-1]
    saveDict = {}
    CandlePatterns().findPattern(df, {}, saveDict)
    names = saveDict["Pattern"].split(", ")
    assert names[0] == "Bullish Marubozu" and "Bullish Engulfing" in names
    assert CandlePatterns.hasAnyPattern(saveDict["Pattern"], CandlePatterns.reversalPatternsBullish)
    assert not CandlePatterns.hasAnyPattern(saveDict["Pattern"], CandlePatterns.reversalPatternsBearish)


def test_bearish_marubozu_keeps_the_patterns_before_it():
    rows = [(100.0, 100.5, 99.5, 100.1)] * 20 + [(104.0, 104.0, 99.0, 99.0)]
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])[::-1]
    screenDict, saveDict = {"Pattern": "NR4"}, {"Pattern": "NR4"}
    CandlePatterns().findPattern(df, screenDict, saveDict)
    assert "Bearish Marubozu" in saveDict["Pattern"].split(", ")
    assert screenDict["Pattern"].startswith("NR4, ")


def test_hammer_filter_does_not_accept_an_inverted_hammer():
    close = [130.0 - i for i in range(21)]
    rows = [(c + 1, c + 1.5, c - 0.5, c) for c in close] + [(108.0, 112.0, 107.95, 108.5)]
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"])[::-1]
    saveDict = {}
    assert CandlePatterns().findPattern(df, {}, saveDict, "Inverted Hammer")
    assert not CandlePatterns().findPattern(df, {}, {}, "Hammer")
