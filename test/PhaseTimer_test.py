"""Fast, network-free tests for phase timing and the large-deals prefetch."""
import threading
import time
from unittest.mock import MagicMock, patch

import pytest

from pkscreener.classes import PhaseTimer


def test_phase_timer_logs_name_and_duration():
    logger = MagicMock()
    with patch.object(PhaseTimer, "default_logger", return_value=logger):
        with PhaseTimer.phase_timer("loadStockData"):
            pass
    msg = logger.debug.call_args[0][0]
    assert msg.startswith("PHASE_TIMING loadStockData took ")
    assert "(t+" in msg


def test_phase_timer_logs_even_when_block_raises():
    logger = MagicMock()
    with patch.object(PhaseTimer, "default_logger", return_value=logger):
        with pytest.raises(ValueError):
            with PhaseTimer.phase_timer("scan"):
                raise ValueError("boom")
    assert "PHASE_TIMING scan took" in logger.debug.call_args[0][0]


def test_phase_timer_never_breaks_caller_when_logging_fails():
    with patch.object(PhaseTimer, "default_logger", side_effect=RuntimeError("no logger")):
        with PhaseTimer.phase_timer("scan"):
            value = 42
    assert value == 42


@pytest.fixture
def globals_module():
    import pkscreener.globals as g

    g._largeDealsThread = None
    yield g
    g._largeDealsThread = None


def test_large_deals_prefetch_runs_in_background_and_wait_joins(globals_module):
    g = globals_module
    started, release = threading.Event(), threading.Event()

    def slow_load():
        started.set()
        release.wait(5)

    with patch.object(g.Utility.tools, "loadLargeDeals", side_effect=slow_load):
        t0 = time.monotonic()
        g._startLargeDealsPrefetch()
        assert time.monotonic() - t0 < 1  # caller is not blocked
        assert started.wait(2)
        assert g._largeDealsThread.is_alive()
        release.set()
        g._waitForLargeDealsPrefetch(timeout=5)
        assert not g._largeDealsThread.is_alive()


def test_large_deals_wait_is_bounded_by_timeout(globals_module):
    g = globals_module
    release = threading.Event()
    with patch.object(g.Utility.tools, "loadLargeDeals", side_effect=lambda: release.wait(5)):
        g._startLargeDealsPrefetch()
        t0 = time.monotonic()
        g._waitForLargeDealsPrefetch(timeout=0.2)
        assert time.monotonic() - t0 < 2
        release.set()
        g._largeDealsThread.join(2)


def test_large_deals_prefetch_not_started_twice(globals_module):
    g = globals_module
    release = threading.Event()
    calls = []
    with patch.object(g.Utility.tools, "loadLargeDeals", side_effect=lambda: (calls.append(1), release.wait(5))):
        g._startLargeDealsPrefetch()
        g._startLargeDealsPrefetch()
        release.set()
        g._largeDealsThread.join(2)
    assert len(calls) == 1


def test_wait_without_prefetch_is_noop(globals_module):
    globals_module._waitForLargeDealsPrefetch(timeout=0.1)
