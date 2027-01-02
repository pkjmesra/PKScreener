"""Candlestick chart for Final Results: symbol rows, daily candles from the stock-data pickle, the live tick merge,
1D / 1W / 1M candles and the renderer. Offline: temporary pickles, a fake tick source, no terminal."""
import datetime as dt
import json
import pickle

import pandas as pd
import pytest

from pkscreener.classes.tui import charts, tick_feed


def _daily(days=10, start="2026-12-21"):
    idx = pd.bdate_range(start, periods=days)
    base = [100 + i for i in range(days)]
    return pd.DataFrame({"Open": base, "High": [b + 3 for b in base], "Low": [b - 2 for b in base],
                         "Close": [b + 1 for b in base], "Volume": [1000 + i for i in range(days)]}, index=idx)


def test_the_symbol_is_the_leftmost_cell_and_the_header_is_not_a_row():
    assert charts.symbol_of_row("|KIOCL | 319.9|6.0%  |460.4x|") == "KIOCL"
    assert charts.symbol_of_row("\x1b[92m|RML   |1127  |4.9%  |\x1b[0m") == "RML"
    assert charts.symbol_of_row("|Stock |LTP   |%Chng |volume|") is None         # header has lower case
    assert charts.symbol_of_row("  Found 12 results") is None


def test_candles_come_from_the_wide_pickle_and_the_dict_shapes(tmp_path):
    daily = _daily()
    wide = pd.concat({"KIOCL": daily, "RML": daily * 2}, axis=1)        # MultiIndex: symbol on level 0
    assert charts.frame_from_pickle(wide, "KIOCL")["Close"].iloc[0] == daily["Close"].iloc[0]
    assert charts.frame_from_pickle(wide, "NOPE") is None
    lower = daily.rename(columns=str.lower)                              # lower-case columns are accepted
    assert charts.frame_from_pickle({"KIOCL": lower}, "KIOCL").columns.tolist() == list(charts._FIELDS)
    packed = {"data": daily.values.tolist(), "columns": list(daily.columns), "index": [str(d) for d in daily.index]}
    assert len(charts.frame_from_pickle({"KIOCL": packed}, "KIOCL")) == len(daily)


def test_load_daily_reads_the_newest_local_pickle_and_never_touches_the_network_when_it_has_the_symbol(tmp_path):
    (tmp_path / "stock_data_old.pkl").write_bytes(pickle.dumps({"KIOCL": _daily(3)}))
    newer = tmp_path / "stock_data_new.pkl"
    newer.write_bytes(pickle.dumps({"KIOCL": _daily(5)}))
    assert len(charts.load_daily("KIOCL", str(tmp_path), fetch_remote=lambda: pytest.fail("no network"))) == 5
    called = []
    assert charts.load_daily("ABSENT", str(tmp_path), fetch_remote=lambda: called.append(1)) is None and called


def test_today_is_merged_into_the_current_candle_and_a_new_day_is_appended():
    daily = _daily(3, start="2026-12-29")
    today = daily.index[-1]
    merged = charts.merge_tick(daily, {"open": 200, "high": 500, "low": 50, "close": 150, "volume": 9999}, today)
    row = merged.loc[today]
    assert row["High"] == 500 and row["Low"] == 50 and row["Close"] == 150 and row["Volume"] == 9999
    assert row["Open"] == daily.loc[today, "Open"]                       # the open of the day is kept
    tomorrow = today + pd.Timedelta(days=1)
    appended = charts.merge_tick(daily, {"open": 120, "high": 121, "low": 119, "close": 120.5, "volume": 10}, tomorrow)
    assert len(appended) == len(daily) + 1 and appended.loc[tomorrow, "Open"] == 120
    assert charts.merge_tick(daily, {"close": 0}, today) is daily       # unusable tick: unchanged
    assert charts.merge_tick(daily, {"close": "oops"}, today) is daily


def test_weekly_and_monthly_candles_aggregate_the_daily_ones():
    daily = _daily(40, start="2026-12-01")
    week = charts.resample(daily, "1W")
    month = charts.resample(daily, "1M")
    assert len(week) >= 6 and len(month) >= 1
    first_week = week.iloc[0]                           # the first Friday-ending week of the data
    in_week = daily[daily.index <= first_week.name]
    assert first_week["Open"] == in_week["Open"].iloc[0] and first_week["High"] == in_week["High"].max()
    assert first_week["Close"] == in_week["Close"].iloc[-1]
    assert month["Volume"].sum() == daily["Volume"].sum()
    assert charts.resample(daily, "1D") is daily


def test_the_summary_names_the_last_candle_and_its_change():
    text = charts.summary(_daily(3))
    assert "O 102.00" in text and "C 103.00" in text and "%" in text
    assert charts.summary(None) == ""


def test_rendered_candles_fill_the_requested_box_and_colour_by_direction():
    rows = charts.render_candles(_daily(30), width=60, height=12)
    assert len(rows) == 12 and all(len(r.plain) == 60 for r in rows)
    styles = {str(span.style) for r in rows for span in r.spans}
    assert "bold green" in styles                                       # rising candles
    assert any(ch in "█▀▄" for r in rows for ch in r.plain)
    assert "132.00" in rows[0].plain                    # top label = the highest high


def test_the_renderer_copes_with_too_little_room_or_no_data():
    assert all(r.plain == "" for r in charts.render_candles(_daily(3), width=8, height=10))
    assert all(r.plain == "" for r in charts.render_candles(None, width=60, height=5))


# ------------------------------------------------------------------ tick feed
def _ticks(symbol="KIOCL", close=150.0):
    return json.dumps({"738561": {"trading_symbol": symbol, "ohlcv": {"open": 120, "high": 160, "low": 110,
                                                                       "close": close, "volume": 5000}},
                       "1": {"trading_symbol": "NOOHLC"}}).encode()


class Fetch:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, etag):
        self.calls.append(etag)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


MARKET_TIME = dt.datetime(2027, 1, 4, 10, 0, tzinfo=tick_feed.IST)       # a Monday, 10:00 IST
NIGHT = dt.datetime(2027, 1, 4, 22, 0, tzinfo=tick_feed.IST)
WEEKEND = dt.datetime(2027, 1, 2, 10, 0, tzinfo=tick_feed.IST)


def test_market_hours_are_weekday_cash_session_only_by_local_clock():
    assert tick_feed.market_open(MARKET_TIME) and not tick_feed.market_open(NIGHT)
    assert not tick_feed.market_open(WEEKEND)
    assert tick_feed.market_open(dt.datetime(2027, 1, 4, 15, 30, tzinfo=tick_feed.IST))
    assert not tick_feed.market_open(dt.datetime(2027, 1, 4, 15, 31, tzinfo=tick_feed.IST))


def test_the_feed_reads_new_ticks_then_sends_the_etag_and_gets_304s_cheaply():
    fetch = Fetch((200, _ticks(close=150.0), '"v1"'), (304, None, '"v1"'))
    feed = tick_feed.TickFeed(fetch=fetch, now=lambda: MARKET_TIME, clock=lambda: 0.0)
    assert feed.poll() is True and feed.ohlcv_for("KIOCL")["close"] == 150.0
    assert "NOOHLC" not in feed.index                                   # no OHLCV block: not indexed
    assert feed.poll() is False                                         # not due yet (30 s)
    feed.clock = lambda: 31.0
    assert feed.poll() is False and fetch.calls == [None, '"v1"']      # 304: nothing parsed, nothing changed
    assert feed.ohlcv_for("KIOCL")["close"] == 150.0                    # last good ticks stay


def test_no_request_outside_market_hours_and_none_without_a_chart_poll():
    fetch = Fetch((200, _ticks(), '"v1"'))
    feed = tick_feed.TickFeed(fetch=fetch, now=lambda: NIGHT, clock=lambda: 0.0)
    assert feed.poll() is False and fetch.calls == []
    assert feed.poll(force=True) is True                                # an explicit refresh still works


def test_failures_back_off_and_keep_the_last_good_ticks():
    fetch = Fetch((200, _ticks(close=150.0), '"v1"'), OSError("offline"), (200, _ticks(close=151), '"v2"'))
    clock = {"t": 0.0}
    feed = tick_feed.TickFeed(fetch=fetch, now=lambda: MARKET_TIME, clock=lambda: clock["t"], max_interval=300)
    feed.poll()
    clock["t"] = 31.0
    assert feed.poll() is False and feed.error and feed.interval == 60
    clock["t"] = 60.0
    assert feed.poll() is False and len(fetch.calls) == 2                  # backed off: not due 29 s after the failure
    clock["t"] = 200.0
    assert feed.poll() is True and feed.ohlcv_for("KIOCL")["close"] == 151 and feed.interval == 30


def test_a_bad_body_is_reported_and_keeps_the_previous_index():
    fetch = Fetch((200, _ticks(close=150.0), '"v1"'), (200, b"<html>not json", '"v2"'))
    feed = tick_feed.TickFeed(fetch=fetch, now=lambda: MARKET_TIME, clock=lambda: 0.0)
    feed.poll()
    feed.clock = lambda: 100.0
    assert feed.poll() is False and "unreadable" in feed.error
    assert feed.ohlcv_for("KIOCL")["close"] == 150.0
