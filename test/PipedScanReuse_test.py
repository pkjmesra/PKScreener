"""Fast, network-free tests for stock-data reuse between piped (">|") scan steps."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import pkscreener.globals as G


@pytest.fixture
def state(monkeypatch):
    """Isolated module state: daily config, 3 stocks loaded, chain in progress."""
    cfg = MagicMock()
    cfg.isIntradayConfig.return_value = False
    cfg.period, cfg.duration = "1y", "1d"
    monkeypatch.setattr(G, "configManager", cfg)
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options="X:0:31:AAA,BBB:D:>", monitor=None))
    monkeypatch.setattr(G, "stockDictPrimary", {"AAA": 1, "BBB": 2, "CCC": 3})
    monkeypatch.setattr(G, "stockDictSecondary", {})
    monkeypatch.setattr(G, "loadedStockData", True)
    monkeypatch.setattr(G, "pipedDataReuse", True)
    monkeypatch.setattr(G, "loadedDataSignature", (False, "1y", "1d", False))
    return cfg


def test_set_flag_toggles_module_state(monkeypatch):
    monkeypatch.setattr(G, "pipedDataReuse", False)
    G.setPipedDataReuse(True)
    assert G.pipedDataReuse is True
    G.setPipedDataReuse(False)
    assert G.pipedDataReuse is False


def test_keep_data_between_steps_when_chain_active(state):
    assert G._canKeepDataForPipedStep() is True


@pytest.mark.parametrize("attr,value", [
    ("pipedDataReuse", False),            # not inside a piped chain (e.g. monitor cycle)
    ("loadedStockData", False),
    ("stockDictPrimary", {}),
    ("loadedDataSignature", None),
    ("loadedDataSignature", (True, "1y", "1d", False)),   # was loaded for intraday
    ("loadedDataSignature", (False, "1d", "1m", False)),  # different period/duration
])
def test_do_not_keep_data_when_unsafe(state, monkeypatch, attr, value):
    monkeypatch.setattr(G, attr, value)
    assert G._canKeepDataForPipedStep() is False


def test_do_not_keep_data_for_non_scanner_menus(state, monkeypatch):
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options="C:0:31:AAA:D:>", monitor=None))
    assert G._canKeepDataForPipedStep() is False


def test_do_not_keep_data_when_config_switched_to_intraday(state):
    state.isIntradayConfig.return_value = True
    assert G._canKeepDataForPipedStep() is False


def test_reuse_narrows_dict_to_requested_stocks(state):
    G._reuseOrDiscardDataForPipedStep("X", ["AAA", "BBB"])
    assert G.stockDictPrimary == {"AAA": 1, "BBB": 2}
    assert G.loadedStockData is True


def test_single_stock_step_is_narrowed_not_left_with_whole_universe(state):
    # Without narrowing, a one-stock step (no comma in options) would scan every loaded key.
    G._reuseOrDiscardDataForPipedStep("X", ["AAA"])
    assert list(G.stockDictPrimary) == ["AAA"]


def test_missing_stock_forces_normal_reload_from_empty_dicts(state):
    G._reuseOrDiscardDataForPipedStep("X", ["AAA", "ZZZ"])
    assert G.loadedStockData is False
    assert G.stockDictPrimary == {} and G.stockDictSecondary == {}


def test_intraday_data_needed_but_never_loaded_forces_reload(state, monkeypatch):
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options="X:0:33:3:AAA:D:>", monitor=None))
    G._reuseOrDiscardDataForPipedStep("X", ["AAA"])
    assert G.loadedStockData is False


def test_intraday_data_reused_when_it_was_loaded(state, monkeypatch):
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options="X:0:33:3:AAA:D:>", monitor=None))
    monkeypatch.setattr(G, "loadedDataSignature", (False, "1y", "1d", True))
    monkeypatch.setattr(G, "stockDictSecondary", {"AAA": 9, "CCC": 8})
    G._reuseOrDiscardDataForPipedStep("X", ["AAA"])
    assert G.loadedStockData is True
    assert G.stockDictSecondary == {"AAA": 9}


def test_empty_request_never_reuses(state):
    G._reuseOrDiscardDataForPipedStep("X", [])
    assert G.loadedStockData is False


@pytest.mark.parametrize("options,monitor,expected", [
    ("X:12:9:2.5:>|X:0:31:", None, False),
    ("X:12:9:2.5:>|X:0:31: i 5m:i", None, True),   # piped + intraday
    ("X:12:33:3:", None, True),
    ("X:12:32:", None, True),
    ("X:12:38:", None, True),
    ("X:12:9:2.5:", object(), True),                # monitor mode
    (None, None, False),
])
def test_requires_secondary_data(monkeypatch, options, monitor, expected):
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options=options, monitor=monitor))
    assert G._requiresSecondaryData("X") is expected
    assert G._requiresSecondaryData("C") is False
