"""Fast, network-free tests for the scan performance optimisations."""
import threading
import time
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from pkscreener.classes.ScreeningStatistics import rolling_last_pctile


def _reference(values):
    return (
        pd.Series(values)
        .rolling(20, min_periods=10)
        .apply(lambda x: pd.Series(x).rank(pct=True).iloc[-1], raw=False)
        .to_numpy()
    )


@pytest.mark.parametrize("seed", range(10))
def test_rolling_last_pctile_matches_pandas_rank(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(1, 120))
    values = rng.integers(0, 15, n).astype(float)  # many ties
    values[rng.random(n) < 0.15] = np.nan
    np.testing.assert_allclose(rolling_last_pctile(values), _reference(values), equal_nan=True)


def test_rolling_last_pctile_empty_and_short_input():
    assert len(rolling_last_pctile([])) == 0
    assert np.isnan(rolling_last_pctile([1.0, 2.0, 3.0])).all()  # fewer than min_periods


def test_preprocess_data_adds_expected_columns_in_order():
    import pkscreener.classes.ScreeningStatistics as SS
    from PKDevTools.classes.log import default_logger

    from pkscreener.classes import ConfigManager

    cm = ConfigManager.tools()
    cm.useEMA = False
    cm.daysToLookback = 22
    idx = pd.date_range("2024-01-01", periods=260, freq="D")[::-1]  # newest first
    rng = np.random.default_rng(1)
    close = pd.Series(100 + rng.normal(0, 1, 260).cumsum(), index=idx)
    df = pd.DataFrame(
        {"open": close, "high": close + 1, "low": close - 1, "close": close,
         "volume": rng.integers(1000, 5000, 260)},
        index=idx,
    )
    full, trimmed = SS.ScreeningStatistics(cm, default_logger()).preprocessData(df, daysToLookback=22)
    for col in ["SMA", "LMA", "SSMA", "SSMA20", "Volatility", "VolMA", "RSI", "CCI",
                "FASTK", "FASTD", "Volume_Pctile"]:
        assert col in full.columns
    assert list(full.columns).index("SMA") < list(full.columns).index("RSI") < list(full.columns).index("Volume_Pctile")
    assert len(trimmed) == 22
    assert full["Volume_Pctile"].between(0, 1).all()


@pytest.fixture
def g():
    import pkscreener.globals as globals_module

    globals_module._pendingPostScanTasks.clear()
    yield globals_module
    globals_module._pendingPostScanTasks.clear()


def test_post_scan_task_runs_inline_when_not_a_workflow_run(g):
    with patch.object(g, "_canRunPostScanAsync", return_value=False):
        future = g._submitPostScanTask(lambda x: x * 2, 21)
    assert future.done() and future.result() == 42
    assert g._pendingPostScanTasks == []


def test_post_scan_task_exception_is_captured_not_raised_when_inline(g):
    def boom():
        raise ValueError("x")

    with patch.object(g, "_canRunPostScanAsync", return_value=False):
        future = g._submitPostScanTask(boom)
    with pytest.raises(ValueError):
        future.result()


def test_post_scan_tasks_overlap_and_are_awaited_before_send(g):
    started = []
    release = threading.Event()

    def slow(name):
        started.append(name)
        release.wait(3)
        return name

    with patch.object(g, "_canRunPostScanAsync", return_value=True):
        f1 = g._submitPostScanTask(slow, "news")
        f2 = g._submitPostScanTask(slow, "image")
        deadline = time.monotonic() + 2
        while len(started) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert sorted(started) == ["image", "news"]  # both running concurrently
        assert not f1.done() and not f2.done()
        release.set()
        g._awaitPostScanTasks(timeout=5)
    assert f1.done() and f2.done() and g._pendingPostScanTasks == []


def test_future_result_returns_default_for_none_and_failures(g):
    assert g._futureResult(None, []) == []
    with patch.object(g, "_canRunPostScanAsync", return_value=False):
        bad = g._submitPostScanTask(lambda: 1 / 0)
    assert g._futureResult(bad, "dflt") == "dflt"


def test_async_only_for_unattended_runs(g, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("RUNNER", "GitHub_Actions")
    with patch.object(g, "userPassedArgs", SimpleNamespace(user=None, monitor=None)):
        assert g._canRunPostScanAsync()
    with patch.object(g, "userPassedArgs", SimpleNamespace(user="123", monitor=None)):
        assert not g._canRunPostScanAsync()
    with patch.object(g, "userPassedArgs", SimpleNamespace(user=None, monitor="X")):
        assert not g._canRunPostScanAsync()
    monkeypatch.delenv("RUNNER")
    with patch.object(g, "userPassedArgs", SimpleNamespace(user=None, monitor=None)):
        assert not g._canRunPostScanAsync()
