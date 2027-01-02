"""Final Results rows are selectable; Enter / a second click opens the symbol's chart in place of Progress; the
chart follows the period keys and closes with Esc. Offline: the chart's worker and the tick poller are stubbed, the
final table is written into the app's own buffer."""
import pandas as pd
import pytest

from pkscreener.classes.tui import chart_view, charts


TABLE = [
    "  Final results",
    "|Stock |LTP   |%Chng |volume|",
    "|KIOCL | 319.9|6.0%  |460.4x|",
    "|RML   |1127  |4.9%  |128.0x|",
    "  Found 2 results",
]


def _ui(monkeypatch, tmp_path):
    from pkscreener.classes.tui.app import PKTui
    ui = PKTui(use_threads=False, persist_layout=False)
    ui.active = True
    ui.mode = "busy"
    ui.results_mode = True
    for line in TABLE:
        ui.final.write(line + "\n")
    monkeypatch.setattr(ui, "_start_ticks", lambda: None)            # no tick worker in tests
    monkeypatch.setattr(chart_view.ChartPane, "load", lambda self: setattr(self, "status", "missing"))
    return ui


def _daily(n=12):
    idx = pd.bdate_range("2026-12-01", periods=n)
    base = [100.0 + i for i in range(n)]
    return pd.DataFrame({"Open": base, "High": [b + 2 for b in base], "Low": [b - 1 for b in base],
                         "Close": [b + 1 for b in base], "Volume": [1000] * n}, index=idx)


def test_down_and_up_move_the_highlight_from_one_symbol_row_to_the_next(monkeypatch, tmp_path):
    ui = _ui(monkeypatch, tmp_path)
    ui.focus = "final"
    ui.handle_key("DOWN")
    assert ui._final_symbol(ui.final_sel) == "KIOCL"
    ui.handle_key("DOWN")
    assert ui._final_symbol(ui.final_sel) == "RML"
    ui.handle_key("DOWN")                                           # stays on the last row
    assert ui._final_symbol(ui.final_sel) == "RML"
    ui.handle_key("UP")
    assert ui._final_symbol(ui.final_sel) == "KIOCL"


def test_the_highlighted_row_is_drawn_reversed_and_only_it(monkeypatch, tmp_path):
    ui = _ui(monkeypatch, tmp_path)
    ui.focus = "final"
    ui.handle_key("DOWN")
    lines = ui._final_decorate(ui.final.snapshot(stable=True))
    marked = [i for i, l in enumerate(lines) if "\x1b[7m" in l]
    assert marked == [ui.final_sel]


def test_enter_opens_the_chart_in_place_of_progress_and_esc_brings_progress_back(monkeypatch, tmp_path):
    ui = _ui(monkeypatch, tmp_path)
    ui.focus = "final"
    ui.handle_key("DOWN")
    ui.handle_key("DOWN")
    ui.handle_key("ENTER")
    assert ui.chart is not None and ui.chart.symbol == "RML"
    assert ui.focus == "main" and ui.side_shown() is False          # Progress is replaced; Debug/Live hidden
    assert ui.chart.period == "1D"                                  # default period
    ui.handle_key("ESC")
    assert ui.chart is None and ui.focus == "final"


def test_period_keys_switch_between_day_week_and_month_candles(monkeypatch, tmp_path):
    ui = _ui(monkeypatch, tmp_path)
    ui.focus = "final"
    ui.handle_key("DOWN")
    ui.handle_key("ENTER")
    ui.handle_key("CHAR:w")
    assert ui.chart.period == "1W"
    ui.handle_key("CHAR:M")
    assert ui.chart.period == "1M"
    ui.handle_key("CHAR:1")
    assert ui.chart.period == "1D"


def test_enter_without_a_result_row_does_nothing_and_the_window_still_scrolls(monkeypatch, tmp_path):
    from pkscreener.classes.tui.app import PKTui
    ui = PKTui(use_threads=False, persist_layout=False)
    ui.active = True
    ui.final.write("  no table here\n")
    ui.focus = "final"
    assert ui._final_nav("DOWN") is False and ui.chart is None


def test_a_click_selects_a_row_and_a_second_click_opens_its_chart(monkeypatch, tmp_path):
    ui = _ui(monkeypatch, tmp_path)
    m = ui.metrics(160, 48)
    lines = ui.final.snapshot(stable=True)
    ui._final_visible = list(lines)                                 # what the window drew, top row first
    row = lines.index(next(l for l in lines if "RML" in l))
    y = 4 + m["top_h"] + row
    ui._final_click(y, m)
    assert ui._final_symbol(ui.final_sel) == "RML" and ui.chart is None
    ui._final_click(y, m)
    assert ui.chart is not None and ui.chart.symbol == "RML"


def test_a_chart_renders_candles_and_says_when_there_is_no_data(monkeypatch, tmp_path):
    import io
    from rich.console import Console
    ui = _ui(monkeypatch, tmp_path)
    ui.focus = "final"
    ui.handle_key("DOWN")
    ui.handle_key("ENTER")
    ui.chart.daily = _daily()
    ui.chart.status = "ready"
    ui.chart.on_change = lambda: None
    out = io.StringIO()
    ui._console = Console(file=out, force_terminal=True, width=150, height=40, color_system="truecolor")
    ui._console.print(ui.render())
    text = out.getvalue()
    assert "Chart" in text and "KIOCL" in text and "1 day" in text and "Esc close" in text
    ui.chart.status = "missing"
    assert "no daily data" in ui.chart.live_label()


def test_the_chart_pane_folds_in_live_ticks_for_today_only(monkeypatch, tmp_path):
    from pkscreener.classes.tui import tick_feed
    feed = tick_feed.TickFeed(fetch=lambda url, etag: (200, b"{}", '"x"'), now=lambda: None)
    feed.index = {"KIOCL": {"open": 100, "high": 200, "low": 90, "close": 190, "volume": 7}}
    feed.version = 1
    idx = pd.bdate_range("2026-12-01", periods=3)
    daily = pd.DataFrame({"Open": [1.0, 2, 3], "High": [2.0, 3, 4], "Low": [0.5, 1, 2], "Close": [1.5, 2.5, 3.5],
                          "Volume": [1, 1, 1]}, index=idx)
    pane = chart_view.ChartPane("KIOCL", str(tmp_path), feed, now=lambda: pd.Timestamp("2026-12-03 11:00",
                                                                                     tz=tick_feed.IST))
    pane.daily, pane.status = daily, "ready"
    last = pane.candles().iloc[-1]
    assert last["Close"] == 190 and last["High"] == 200
    assert pane.candles().iloc[0]["Close"] == 1.5                    # earlier days are untouched
