"""Fast, network-free tests for phase timing and the large-deals prefetch."""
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
