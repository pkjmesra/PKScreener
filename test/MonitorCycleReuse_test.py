"""Fast, network-free tests for stock-data reuse between monitor (-m) cycles."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import pkscreener.globals as G


def _candles(close, rows=1):
    return {"index": [f"2026-12-2{i}" for i in range(rows)], "data": [[1, 2, 0, close, 10]] * rows}


class Clock:
    now = 1000.0

    def monotonic(self):
        return self.now


@pytest.fixture
def mon(monkeypatch):
    """Monitor run, daily config, nothing loaded yet. The market is closed and the clock is ours."""
    cfg = MagicMock()
    cfg.isIntradayConfig.return_value = False
    cfg.period, cfg.duration = "1y", "1d"
    clock = Clock()
    apply_ticks = MagicMock(side_effect=lambda stockDict, stockCodes=None: stockDict)
    monkeypatch.setattr(G, "configManager", cfg)
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options="X:12:9:2.5:", monitor="X:12:9:2.5:"))
    monkeypatch.setattr(G, "monitorDataStore", {})
    monkeypatch.setattr(G, "monitorWorkersKey", None)
    monkeypatch.setattr(G, "stockDictPrimary", {})
    monkeypatch.setattr(G, "stockDictSecondary", {})
    monkeypatch.setattr(G, "loadedStockData", False)
    monkeypatch.setattr(G, "time", clock)
    monkeypatch.setattr(G, "_isMarketLive", lambda: False)
    monkeypatch.setattr(G.PKAssetsManager, "_apply_fresh_ticks_to_data", apply_ticks)
    return SimpleNamespace(clock=clock, apply_ticks=apply_ticks, cfg=cfg)


def _load(monkeypatch, primary, secondary=None, requested=None):
    """Pretend loadDatabaseOrFetch just loaded these stocks."""
    monkeypatch.setattr(G, "stockDictPrimary", primary)
    monkeypatch.setattr(G, "stockDictSecondary", secondary if secondary is not None else {k: _candles(1) for k in primary})
    G._rememberDataForMonitor(requested if requested is not None else list(primary), True)


def _entry():
    return next(iter(G.monitorDataStore.values()))


def test_nothing_remembered_outside_monitor_mode(mon, monkeypatch):
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options="X:12:9:2.5:", monitor=None))
    _load(monkeypatch, {"AAA": _candles(5)})
    assert G.monitorDataStore == {}
    assert G._canKeepDataForMonitorCycle() is False


def test_keep_dicts_only_once_something_was_remembered(mon, monkeypatch):
    assert G._canKeepDataForMonitorCycle() is False
    _load(monkeypatch, {"AAA": _candles(5)})
    assert G._canKeepDataForMonitorCycle() is True


def test_second_cycle_reuses_without_reloading_and_narrows_to_requested(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5), "BBB": _candles(6), "CCC": _candles(7)})
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA", "BBB"])
    assert G.loadedStockData is True
    assert set(G.stockDictPrimary) == {"AAA", "BBB"}
    assert set(G.stockDictSecondary) == {"AAA", "BBB"}
    assert set(_entry()["primary"]) == {"AAA", "BBB", "CCC"}  # the kept data is not narrowed
    mon.apply_ticks.assert_not_called()


def test_stock_without_cache_data_does_not_force_a_reload_every_cycle(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5)}, requested=["AAA", "NODATA"])
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA", "NODATA"])
    assert G.loadedStockData is True
    assert list(G.stockDictPrimary) == ["AAA"]


def test_unseen_stock_discards_and_forces_a_normal_load(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5)})
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA", "ZZZ"])
    assert G.loadedStockData is False
    assert G.stockDictPrimary == {} and G.stockDictSecondary == {}


def test_loading_the_new_stocks_widens_the_kept_data(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5)})
    version = _entry()["version"]
    _load(monkeypatch, {"ZZZ": _candles(9)})
    assert set(_entry()["primary"]) == {"AAA", "ZZZ"}
    assert _entry()["version"] > version
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA", "ZZZ"])
    assert G.loadedStockData is True


@pytest.mark.parametrize("menu,requested", [("C", ["AAA"]), ("X", [])])
def test_never_reuses_for_other_menus_or_empty_requests(mon, monkeypatch, menu, requested):
    _load(monkeypatch, {"AAA": _candles(5)})
    G._reuseOrDiscardDataForMonitorCycle(menu, requested)
    assert G.loadedStockData is False


def test_different_candle_configuration_is_a_miss(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5)})
    mon.cfg.period, mon.cfg.duration = "1d", "5m"
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])
    assert G.loadedStockData is False


def test_new_trading_day_is_a_miss(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5)})
    store = G.monitorDataStore
    key = next(iter(store))
    store[key[:-1] + ("1999-01-01",)] = store.pop(key)
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])
    assert G.loadedStockData is False


def test_after_hours_never_applies_ticks_however_old_the_data_is(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5)})
    mon.clock.now += 3600
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])
    mon.apply_ticks.assert_not_called()


def test_market_open_ticks_applied_only_every_two_minutes(mon, monkeypatch):
    monkeypatch.setattr(G, "_isMarketLive", lambda: True)
    _load(monkeypatch, {"AAA": _candles(5)})
    mon.clock.now += G.MONITOR_TICK_REFRESH_SECONDS - 1
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])
    mon.apply_ticks.assert_not_called()
    mon.clock.now += 1
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])
    assert mon.apply_ticks.call_count == 2  # primary + secondary
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])  # just refreshed: not due again
    assert mon.apply_ticks.call_count == 2


def test_version_moves_only_when_ticks_changed_the_data(mon, monkeypatch):
    monkeypatch.setattr(G, "_isMarketLive", lambda: True)
    _load(monkeypatch, {"AAA": _candles(5)})
    version = _entry()["version"]
    mon.clock.now += 200
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])  # ticks identical to what is held
    assert _entry()["version"] == version

    def change(stockDict, stockCodes=None):
        stockDict["AAA"]["data"] = [[1, 2, 0, 99, 10]]
        return stockDict

    mon.apply_ticks.side_effect = change
    mon.clock.now += 200
    G._reuseOrDiscardDataForMonitorCycle("X", ["AAA"])
    assert _entry()["version"] == version + 1


def test_fingerprint_tracks_last_candle_only_and_tolerates_odd_entries():
    base = {"AAA": _candles(5, rows=3)}
    assert G._dataFingerprint(base) == G._dataFingerprint({"AAA": _candles(5, rows=3)})
    assert G._dataFingerprint(base) != G._dataFingerprint({"AAA": _candles(6, rows=3)})
    assert G._dataFingerprint(base) != G._dataFingerprint({"AAA": _candles(5, rows=4)})
    G._dataFingerprint({"AAA": object(), "BBB": {"index": [], "data": []}})  # must not raise


def test_workers_kept_while_data_unchanged_and_get_the_whole_data_set(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5), "BBB": _candles(6)})
    cleanup = MagicMock()
    monkeypatch.setattr(G.PKScanRunner, "cleanup", cleanup)
    monkeypatch.setattr(G, "consumers", None)
    primary, _ = G._syncWorkersWithMonitorData({"AAA": 1}, {})
    assert set(primary) == {"AAA", "BBB"}  # forked with everything, not just this cycle's view
    monkeypatch.setattr(G, "consumers", [object()])  # now "running"
    G._syncWorkersWithMonitorData({"AAA": 1}, {})
    cleanup.assert_not_called()


def test_workers_recreated_when_data_changed_since_fork(mon, monkeypatch):
    _load(monkeypatch, {"AAA": _candles(5)})
    cleanup = MagicMock()
    monkeypatch.setattr(G.PKScanRunner, "cleanup", cleanup)
    monkeypatch.setattr(G, "consumers", None)
    G._syncWorkersWithMonitorData({}, {})
    monkeypatch.setattr(G, "consumers", [object()])
    monkeypatch.setattr(G, "tasks_queue", object())
    monkeypatch.setattr(G, "results_queue", object())
    _entry()["version"] += 1  # e.g. ticks changed the data
    G._syncWorkersWithMonitorData({}, {})
    cleanup.assert_called_once()
    assert G.consumers is None and G.tasks_queue is None and G.results_queue is None


def test_scan_arguments_untouched_outside_monitor_mode(mon, monkeypatch):
    monkeypatch.setattr(G, "userPassedArgs", SimpleNamespace(options="X:12:9:2.5:", monitor=None))
    cleanup = MagicMock()
    monkeypatch.setattr(G.PKScanRunner, "cleanup", cleanup)
    primary, secondary = {"AAA": 1}, {"AAA": 2}
    assert G._syncWorkersWithMonitorData(primary, secondary) == (primary, secondary)
    cleanup.assert_not_called()
