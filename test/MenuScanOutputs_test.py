"""
Regression tests for the X (scan) menu: every numbered sub-menu option must
dispatch to a scan and produce the same pass/fail output as before.

Runs offline on a fixed synthetic price series (seeded RNG), so it is fast and
needs no network, database or .env file. The expected values are a snapshot of
the current scan logic on that series: if a scan changes its output, this test
fails and the snapshot must be updated deliberately.
"""
import logging
import re
import sys
import os

import numpy as np
import pandas as pd
import pytest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pkscreener.classes.MenuOptions import level2_X_MenuDict
from pkscreener.classes.ScreeningStatistics import ScreeningStatistics
from pkscreener.classes.StockScreener import StockScreener
from pkscreener.classes.ConfigManager import tools


# Sub-menu numbers handled by performValidityCheckForExecuteOptions
# (options 0-10 run inline in screenStocks and need the data fetcher, so they are
# covered by the menu-wiring test below, not by this one).
DISPATCHED_OPTIONS = list(range(11, 50))

# Snapshot of pass (True) / no-match (False) for each option on the seeded series.
EXPECTED_OUTCOMES = {
    11: False, 12: False, 13: True, 14: False, 15: False, 16: False, 17: False,
    18: True, 19: False, 20: False, 21: True, 22: True, 23: False, 24: True,
    25: False, 26: True, 27: False, 28: False, 29: True, 30: False, 31: True,
    32: False, 33: False, 34: False, 35: False, 36: False, 37: False, 38: False,
    39: False, 40: True, 41: True, 42: False, 43: True, 44: False, 45: False,
    46: False, 47: False, 48: False, 49: False,
}


def _seeded_ohlcv(days=300, seed=7):
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0.3, 1.0, days))
    return pd.DataFrame(
        {
            "open": close - 0.5,
            "high": close + 1.5,
            "low": close - 1.5,
            "close": close,
            "volume": rng.integers(100000, 500000, days),
        },
        index=pd.date_range("2026-01-01", periods=days, freq="B"),
    )


@pytest.fixture(scope="module")
def scan_inputs():
    config = tools()
    screener = ScreeningStatistics(config, logging.getLogger("MenuScanOutputs"), False)
    # The pipeline feeds newest-first data into preprocessData.
    fullData, processedData = screener.preprocessData(_seeded_ohlcv().iloc[::-1].copy(), 250)
    return config, screener, fullData, processedData


def _run_option(option, scan_inputs):
    config, screener, fullData, processedData = scan_inputs
    stock_screener = StockScreener()
    return stock_screener.performValidityCheckForExecuteOptions(
        "TEST",
        MagicMock(screener=screener),
        option,
        screener,
        fullData.copy(),
        {},
        {},
        processedData.copy(),
        config,
        3,
        None,
    )


@pytest.mark.parametrize("option", DISPATCHED_OPTIONS)
def test_x_submenu_option_dispatches_and_returns_a_boolean(option, scan_inputs):
    result = _run_option(option, scan_inputs)
    assert isinstance(result, (bool, np.bool_)), f"option {option} returned {result!r}"


def test_x_submenu_outputs_match_snapshot(scan_inputs):
    actual = {option: bool(_run_option(option, scan_inputs)) for option in DISPATCHED_OPTIONS}
    mismatches = {
        option: (EXPECTED_OUTCOMES[option], actual[option])
        for option in DISPATCHED_OPTIONS
        if EXPECTED_OUTCOMES[option] != actual[option]
    }
    assert not mismatches, f"scan outputs changed (expected, actual): {mismatches}"


def test_every_numbered_x_submenu_entry_is_a_dispatched_scan_or_a_known_view():
    """Every numbered entry in the X sub-menu must map to a scan the dispatcher knows
    about, or to one of the non-scan views (0-10 inline scans, 50 last results, 51 news)."""
    numbered = sorted(int(key) for key in level2_X_MenuDict if re.fullmatch(r"\d+", str(key)))
    known_views = set(range(0, 11)) | {50, 51}
    unexpected = [n for n in numbered if n not in set(DISPATCHED_OPTIONS) | known_views]
    assert not unexpected, f"X sub-menu entries with no dispatch path: {unexpected}"
    assert set(DISPATCHED_OPTIONS).issubset(set(numbered)), "a dispatched scan is missing from the menu"
