"""Regression tests for the VCP / Minervini VCP / Short-term-bullish scans on real price series.

Each fixture is the daily OHLCV of one NSE stock up to the 2026-12-31 session (oldest first on disk).
The scan path feeds ``preprocessData`` NEWEST-first, so the helper does the same.  Bug these guard:
``validateVCP`` recorded its troughs at the peak indices (``top_indices`` instead of ``bot_indices``), so
no trough could ever sit between two peaks and ``X:12:7:4`` returned nothing for every stock.
"""
import os

import pandas as pd
import pytest
from PKDevTools.classes.log import default_logger

from pkscreener.classes.ConfigManager import parser, tools
from pkscreener.classes.ScreeningStatistics import ScreeningStatistics

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


@pytest.fixture(scope="module")
def screener():
    cfg = tools()
    cfg.getConfig(parser)
    return ScreeningStatistics(cfg, default_logger()), cfg


def _preprocessed(screener, name):
    scr, cfg = screener
    df = pd.read_csv(os.path.join(FIX, name), index_col="date", parse_dates=True)
    df.index = df.index.tz_localize("Asia/Kolkata")
    df = df.sort_index(ascending=False)  # newest first, exactly as StockScreener feeds it
    full, _ = scr.preprocessData(df.copy(), daysToLookback=cfg.daysToLookback)
    assert full.index[0] > full.index[-1]  # the validators expect newest first
    return full


def test_vcp_scan_finds_a_real_three_leg_vcp(screener):
    scr, _ = screener
    full = _preprocessed(screener, "vcp_TIPSFILMS.csv")
    screen, save = {}, {}
    assert scr.validateVCP(full, screen, save, stockName="TIPSFILMS") is True
    assert "VCP" in save["Pattern"] and "Cons." in save["Pattern"]
    assert save["Score"] > 0


def test_vcp_troughs_come_from_the_lows_not_from_the_peak_bars(screener):
    """The pattern needs peak1 < trough1 < peak2 < ... which is impossible if troughs sit on peak bars."""
    import inspect

    src = inspect.getsource(ScreeningStatistics.validateVCP)
    assert 'for idx in bot_indices[-8:]' in src
    assert src.count("for idx in top_indices[-8:]") == 1


def test_vcp_rejects_a_stock_that_is_not_in_a_vcp(screener):
    scr, _ = screener
    full = _preprocessed(screener, "minervini_CORDSCABLE.csv")
    assert scr.validateVCP(full, {}, {}, stockName="CORDSCABLE") is False


def test_minervini_vcp_finds_a_real_stage_two_vcp(screener):
    scr, _ = screener
    full = _preprocessed(screener, "minervini_CORDSCABLE.csv")
    screen, save = {}, {}
    assert scr.validateVCPMarkMinervini(full, screen, save) is True
    assert save["Pattern"].endswith("VCP(Minervini)")
    assert save["Pattern_Details"].startswith("Pullbacks:")


def test_minervini_vcp_rejects_a_stock_without_the_setup(screener):
    scr, _ = screener
    full = _preprocessed(screener, "vcp_TIPSFILMS.csv")
    assert scr.validateVCPMarkMinervini(full, {}, {}) is False


def test_short_term_bullish_needs_ichimoku_and_finds_a_real_setup(screener):
    talib = pytest.importorskip("talib")
    if not hasattr(talib, "ICHIMOKU"):
        pytest.skip("TA-Lib >= 0.8 (ICHIMOKU) is required")
    scr, _ = screener
    full = _preprocessed(screener, "shortbull_EICHERMOT.csv")
    screen, save = {}, {}
    assert scr.validateShortTermBullish(full, screen, save) is True
