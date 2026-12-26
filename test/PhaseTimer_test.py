"""Fast, network-free tests for phase timing and the large-deals prefetch."""
from unittest.mock import MagicMock, patch

import pytest

from pkscreener.classes import PhaseTimer


def test_phase_timer_logs_name_and_duration(monkeypatch):
    monkeypatch.setenv(PhaseTimer.ENABLE_ENV_VAR, "1")
    logger = MagicMock()
    with patch.object(PhaseTimer, "default_logger", return_value=logger):
        with PhaseTimer.phase_timer("loadStockData"):
            pass
    msg = logger.debug.call_args[0][0]
    assert msg.startswith("PHASE_TIMING loadStockData took ")
    assert "(t+" in msg


def test_phase_timer_logs_even_when_block_raises(monkeypatch):
    monkeypatch.setenv(PhaseTimer.ENABLE_ENV_VAR, "1")
    logger = MagicMock()
    with patch.object(PhaseTimer, "default_logger", return_value=logger):
        with pytest.raises(ValueError):
            with PhaseTimer.phase_timer("scan"):
                raise ValueError("boom")
    assert "PHASE_TIMING scan took" in logger.debug.call_args[0][0]


def test_phase_timer_never_breaks_caller_when_logging_fails(monkeypatch):
    monkeypatch.setenv(PhaseTimer.ENABLE_ENV_VAR, "1")
    with patch.object(PhaseTimer, "default_logger", side_effect=RuntimeError("no logger")):
        with PhaseTimer.phase_timer("scan"):
            value = 42
    assert value == 42


def test_start_worker_with_retry_recovers_from_transient_fork_error():
    from pkscreener.classes.PKScanRunner import PKScanRunner

    worker = MagicMock()
    worker.start.side_effect = [RuntimeError("os.fork is unsafe"), None]
    with patch("time.sleep"):
        PKScanRunner._startWorkerWithRetry(worker, attempts=3, delay=0)
    assert worker.start.call_count == 2


def test_start_worker_with_retry_raises_after_last_attempt():
    from pkscreener.classes.PKScanRunner import PKScanRunner

    worker = MagicMock()
    worker.start.side_effect = RuntimeError("always")
    with patch("time.sleep"), pytest.raises(RuntimeError):
        PKScanRunner._startWorkerWithRetry(worker, attempts=3, delay=0)
    assert worker.start.call_count == 3


def test_silent_by_default(monkeypatch):
    monkeypatch.delenv(PhaseTimer.ENABLE_ENV_VAR, raising=False)
    logger = MagicMock()
    with patch.object(PhaseTimer, "default_logger", return_value=logger):
        with PhaseTimer.phase_timer("scan"):
            pass
    logger.debug.assert_not_called()
