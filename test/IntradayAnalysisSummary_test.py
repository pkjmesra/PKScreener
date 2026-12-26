"""Fast, fully mocked tests for the intraday-analysis summary, the Morningstar guard and
the freshness-verdict cache. No network, no disk beyond tmp_path."""
import types
from unittest.mock import patch

import pandas as pd
import pytest

from pkscreener.classes import MorningstarGuard
from pkscreener.classes.cli.PKCliRunner import IntradayAnalysisRunner as Runner


@pytest.fixture
def runner():
    r = Runner.__new__(Runner)
    r.args = types.SimpleNamespace(options="C:12:9:")
    return r


def _basket(pattern, alert=None, eod=None, high=None, n=None):
    row = {"Stock": "BASKET", "Pattern": pattern}
    if alert is not None:
        row.update({"LTP@Alert": alert, "EoDLTP": eod, "EoDDiff": eod - alert,
                    "DayHigh": high, "DayHighDiff": high - alert, "AlertTime": f"{n} stocks"})
    return row


def test_summary_has_one_row_per_scan_sorted_by_eod_percent(runner):
    df = pd.DataFrame([
        {"Stock": "AAA", "Pattern": "x", "LTP@Alert": 10, "EoDLTP": 11},
        _basket("P_1_1", 1000, 1080, 1100, 8),
        _basket("P_1_3", 1000, 900, 1010, 3),
        _basket("P_1_18"),
    ])
    out = runner._build_scan_summary(df)
    assert len(out) == 3
    assert list(out["EoD %"][:2]) == [8.0, -10.0]
    assert out.iloc[0]["Stocks"] == 8
    assert out.iloc[2]["Stocks"] == 0 and out.iloc[2]["Basket Value@Alert"] == ""


def test_summary_dedupes_repeated_scan_and_ignores_stock_rows(runner):
    df = pd.DataFrame([_basket("P_1_3", 100, 110, 120, 2)] * 2)
    assert len(runner._build_scan_summary(df)) == 1


def test_summary_blank_pattern_baskets_do_not_collapse(runner):
    df = pd.DataFrame([_basket("", 100, 110, 120, 2), _basket("", 200, 210, 220, 2)])
    assert len(runner._build_scan_summary(df)) == 2


def test_summary_none_without_baskets(runner):
    assert runner._build_scan_summary(pd.DataFrame({"Stock": ["AAA"]})) is None
    assert runner._build_scan_summary(None) is None


def test_ensure_scan_row_adds_placeholder_once():
    df = Runner._ensure_scan_row(None, "P_1_5")
    assert len(df) == 1
    assert len(Runner._ensure_scan_row(df, "P_1_5 ")) == 1
    assert len(Runner._ensure_scan_row(df, "P_1_6")) == 2


def test_guard_opens_on_dns_failure_and_skips_lookups():
    MorningstarGuard.reset()
    with patch("socket.getaddrinfo", side_effect=OSError("no dns")) as dns:
        assert MorningstarGuard.is_available(now=0) is False
        assert MorningstarGuard.is_available(now=10) is False
        assert dns.call_count == 1  # breaker open: no further lookups
    MorningstarGuard.reset()


def test_guard_recovers_after_cool_down_and_caches_success():
    MorningstarGuard.reset()
    MorningstarGuard.mark_unavailable(now=0)
    with patch("socket.getaddrinfo", return_value=[("x",)]) as dns:
        assert MorningstarGuard.is_available(now=MorningstarGuard.COOL_DOWN_SECONDS + 1) is True
        assert MorningstarGuard.is_available(now=MorningstarGuard.COOL_DOWN_SECONDS + 2) is True
        assert dns.call_count == 1
    MorningstarGuard.reset()


def test_fair_value_makes_no_network_call_when_guard_open():
    from pkscreener.classes.ScreeningStatistics import ScreeningStatistics
    stats = ScreeningStatistics.__new__(ScreeningStatistics)
    stats.default_logger = types.SimpleNamespace(debug=lambda *a, **k: None, warning=lambda *a, **k: None)
    with patch.object(MorningstarGuard, "is_available", return_value=False), \
         patch("pkscreener.classes.ScreeningStatistics.Stock") as stock:
        assert stats.getFreshMFIStatus("ABC") == (0, 0, None, None)
        stock.assert_not_called()


def test_connection_error_opens_guard():
    from pkscreener.classes.ScreeningStatistics import ScreeningStatistics
    stats = ScreeningStatistics.__new__(ScreeningStatistics)
    stats.default_logger = types.SimpleNamespace(debug=lambda *a, **k: None, warning=lambda *a, **k: None)
    MorningstarGuard.reset()
    with patch.object(MorningstarGuard, "is_available", return_value=True), \
         patch("pkscreener.classes.ScreeningStatistics.Stock", side_effect=ConnectionError("down")), \
         patch.object(MorningstarGuard, "mark_unavailable") as mark:
        assert stats._fetchMorningstarStock("ABC") is None
        mark.assert_called_once()
