"""Fast, network-free tests: user/plan/alerts block beside the QR, tight results banner, report windows,
and the in-process download / log menus of the multi-window UI."""
import io
import re
import types

from rich.console import Console

from pkscreener.classes import tui
from pkscreener.classes.tui import upiqr, userinfo
from pkscreener.classes.tui.app import PKTui

BANNER = "ART-1\nART-2 wide wide wide\nPython 3.11 | v1.2\nNIFTY 50 (1 | 2) | SENSEX (3 | 4)"


import pytest
from pkscreener.classes.tui import app as tui_app


@pytest.fixture(autouse=True)
def _reset_ui():
    yield
    tui_app.set_ui(None)


def _ui(w=180, h=50):
    return PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=w, height=h), use_threads=False, show_qr=True)


def _plain(ui, w=200, h=60):
    out = io.StringIO()
    ui._console = Console(file=out, force_terminal=True, width=w, height=h, color_system="truecolor")
    ui._console.print(ui.render())
    return out.getvalue()


# ------------------------------------------------------------------ formatting
def test_rupees_uses_indian_grouping():
    assert userinfo.rupees(0) == "₹ 0.00"
    assert userinfo.rupees(999.5) == "₹ 999.50"
    assert userinfo.rupees(1234567.5) == "₹ 12,34,567.50"
    assert userinfo.rupees(100000) == "₹ 1,00,000.00"
    assert userinfo.rupees(-1500) == "-₹ 1,500.00"
    assert userinfo.rupees(None) is None and userinfo.rupees("x") is None


def test_plan_label_from_claim_name_or_value():
    assert userinfo.plan_label({"plan": "All_Scans_1_Month", "m": 2000}) == "All Scans 1 Month"
    assert userinfo.plan_label(model=600) == "All Scans 1 Week"
    assert userinfo.plan_label(None) == "" and userinfo.plan_label(model="junk") == ""


def test_rows_show_only_what_is_known():
    assert userinfo.rows(None) == [("UPI", "PKScreener@APL")]
    snap = {"userid": "42", "plan": "", "balance": None}
    assert userinfo.rows(snap) == [("UPI", "PKScreener@APL"), ("User", "42")]
    snap = {"userid": "42", "plan": "All Scans 1 Week", "balance": 1250}
    assert [v for _, v in userinfo.rows(snap)] == ["PKScreener@APL", "42", "All Scans 1 Week", "₹ 1,250.00"]
    lines, width = userinfo.render_rows(snap, max_width=10)
    assert width == 10 and all(len(l.plain) <= 10 for l in lines)


# ------------------------------------------------------------------ cached, non-blocking lookup
def test_userinfo_fetches_once_per_ttl_and_follows_the_user():
    clock = {"t": 0.0}
    calls, who = [], {"uid": "42"}
    info = userinfo.UserInfo(who=lambda: (who["uid"], "") if who["uid"] else (None, ""),
                             fetch=lambda uid: calls.append(uid) or (75.5, "All Scans 1 Day"),
                             clock=lambda: clock["t"], background=False)
    assert info.snapshot() == {"userid": "42", "plan": "All Scans 1 Day", "balance": 75.5}
    info.snapshot(); info.snapshot()
    assert calls == ["42"]                                    # cached
    clock["t"] = userinfo.TTL + 1
    info.snapshot()
    assert calls == ["42", "42"]                              # stale: refreshed
    who["uid"] = "7"
    assert info.snapshot()["userid"] == "7" and calls[-1] == "7"
    who["uid"] = None
    assert info.snapshot() is None                            # logged out: nothing shown


def test_userinfo_survives_a_failing_database():
    def boom(uid):
        raise RuntimeError("db down")
    info = userinfo.UserInfo(who=lambda: ("42", "All Scans 1 Day"), fetch=boom, background=False)
    assert info.snapshot() == {"userid": "42", "plan": "All Scans 1 Day", "balance": None}


def test_userinfo_notifies_when_the_background_fetch_changes_something():
    seen = []
    info = userinfo.UserInfo(who=lambda: ("42", ""), fetch=lambda uid: (10, ""), on_change=lambda: seen.append(1),
                             background=False)
    info.snapshot()
    assert seen == [1]


def test_logged_in_user_needs_a_validated_session(monkeypatch):
    from pkscreener.classes.PKUserRegistration import PKUserRegistration
    reg = PKUserRegistration()
    monkeypatch.setattr(reg, "userID", 42, raising=False)
    monkeypatch.setattr(reg, "plan", {"plan": "All_Scans_1_Week"}, raising=False)
    monkeypatch.setattr(PKUserRegistration, "sessionValidated", classmethod(lambda cls: False))
    assert userinfo.logged_in_user() == (None, "")
    monkeypatch.setattr(PKUserRegistration, "sessionValidated", classmethod(lambda cls: True))
    assert userinfo.logged_in_user() == ("42", "All Scans 1 Week")


# ------------------------------------------------------------------ banner window
def test_banner_window_shows_user_plan_and_balance_beside_the_qr(monkeypatch):
    ui = _ui(); ui.active = True; ui.mode = "menu"
    monkeypatch.setattr(ui.userinfo, "_who", lambda: ("4242", "All Scans 1 Month"))
    monkeypatch.setattr(ui.userinfo, "_fetch", lambda uid: (1500.5, ""))
    ui.userinfo.background = False
    ui.set_banner(BANNER)
    text = _plain(ui)
    assert "PKScreener@APL" in text and "4242" in text and "All Scans 1 Month" in text and "₹ 1,500.50" in text
    assert text.count("\u2580") >= 27 * 14 - 10                 # the QR is still complete


def test_banner_window_shows_only_the_upi_id_when_nobody_is_logged_in(monkeypatch):
    ui = _ui(); ui.active = True; ui.mode = "menu"
    monkeypatch.setattr(ui.userinfo, "_who", lambda: (None, ""))
    ui.set_banner(BANNER)
    text = _plain(ui)
    assert "PKScreener@APL" in text and "User" not in text and "Alerts" not in text


def test_text_block_is_dropped_before_the_qr_when_the_window_is_narrow(monkeypatch):
    ui = _ui(); ui.active = True; ui.mode = "menu"; ui.side_visible = True
    monkeypatch.setattr(ui.userinfo, "_who", lambda: ("4242", "All Scans 1 Month"))
    ui.userinfo.background = False
    monkeypatch.setattr(ui.userinfo, "_fetch", lambda uid: (1.0, ""))
    ui.set_banner(BANNER)
    ui.cmd_w_user = 46               # the width this assertion was written for (the default is now half)
    ui.main_w_user = None            # automatic width: half of what is left of a 170 column terminal
    text = _plain(ui, w=170, h=60)
    assert text.count("\u2580") >= 27 * 14 - 10
    assert text.count("All Scans 1 Month") == 1        # only in the header line: the block beside the QR is dropped


# ------------------------------------------------------------------ results: minimum banner window
def test_results_banner_window_is_only_as_tall_as_banner_or_qr_needs():
    ui = _ui(); ui.active = True; ui.mode = "busy"
    ui.set_banner(BANNER)
    ui.begin_scan(); ui.begin_final()
    qr_rows = upiqr.size()[1]
    assert ui.metrics(180, 50)["top_h"] == qr_rows + 2          # short banner: the QR sets the minimum
    ui.banner_rows = 20
    assert ui.metrics(180, 60)["top_h"] == 22                   # tall banner: banner + two borders, no extras


def test_results_mode_keeps_the_whole_banner_visible_and_summary_in_the_header():
    ui = _ui(); ui.active = True; ui.mode = "busy"
    ui.cmd_w_user = 100              # the command window width this banner layout was written for (half the screen)
    ui.set_banner(BANNER)
    ui.main.write(BANNER + "\n")
    ui.begin_scan(total=100); ui.jit_count = 7
    ui.begin_final()
    ui.main.write("  progress line 1\n  progress line 2\n")
    text = _plain(ui)
    assert "ART-2 wide wide wide" in text and "NIFTY 50" in text and "v1.2" in text   # banner intact
    assert "Scan complete: 7 found of 100" in text                                  # outcome kept in the header


# ------------------------------------------------------------------ report windows (H, Y, U, T, E)
def test_report_uses_the_final_window_like_scan_results(monkeypatch):
    ui = _ui(); ui.active = True
    sent = []
    monkeypatch.setattr(ui, "emit", lambda k, v="": sent.append((k, v)))
    tui_app.set_ui(ui)
    written = []
    monkeypatch.setattr("sys.stdout", types.SimpleNamespace(write=lambda t: written.append(t) or len(t), flush=lambda: None))
    with tui.report("H · Help"):
        pass
    assert ("clear", "final") in sent and ("ch", "final") in sent and sent[-1] == ("ch", "")
    assert ui.results_mode and ui.in_final and "H · Help" in "".join(written)


def test_report_is_a_no_op_without_the_ui():
    ran = []
    with tui.report("x"):
        ran.append(1)
    assert ran == [1]


# ------------------------------------------------------------------ D and L run inside the windows
def test_download_is_queued_in_process_and_flags_are_restored(monkeypatch):
    ui = _ui(); ui.active = True
    tui_app.set_ui(ui)
    args = types.SimpleNamespace(download=False, intraday=None, options=None, pending_piped=None, pending_after=None)
    restored = []
    assert tui.queue_download(args, intraday=True, restore=lambda: restored.append(1))
    assert args.download and args.intraday == "1m" and args.pending_piped == "X:12:0"
    args.pending_after()
    assert args.download is False and args.intraday is None and restored == [1]


def test_download_is_not_queued_without_the_ui():
    args = types.SimpleNamespace(download=False, intraday=None, pending_piped=None)
    assert tui.queue_download(args) is False and args.download is False


def test_download_menu_queues_instead_of_launching_a_child_process(monkeypatch):
    from pkscreener.classes import MainLogic
    ui = _ui(); ui.active = True
    tui_app.set_ui(ui)
    launched = []
    monkeypatch.setattr(MainLogic.os, "system", lambda c: launched.append(c))
    cfg = types.SimpleNamespace(duration="1d", toggles=[], toggleConfig=lambda candleDuration, clearCache=True: cfg.toggles.append(candleDuration))
    args = types.SimpleNamespace(download=False, intraday=None, options=None, pending_piped=None, pending_after=None)
    assert MainLogic._queue_download_in_window(args, cfg, intraday=True)
    assert cfg.toggles == ["1m"] and args.download and not launched
    args.pending_after()
    assert cfg.toggles == ["1m", "1d"] and args.download is False          # config put back


def test_download_menu_falls_back_to_a_child_process_without_the_ui(monkeypatch):
    from pkscreener.classes import MainLogic
    tui_app.set_ui(None)
    args = types.SimpleNamespace(download=False, intraday=None, pending_piped=None)
    cfg = types.SimpleNamespace(duration="1d", toggleConfig=lambda **k: None)
    assert MainLogic._queue_download_in_window(args, cfg, intraday=False) is False


def test_logs_menu_turns_logging_on_in_process(monkeypatch):
    ui = _ui(); ui.active = True
    tui_app.set_ui(ui)
    done = []
    assert tui.enable_logs(setup=lambda **kw: done.append(kw))
    assert done == [{"should_log": True, "trace": False}] and ui.side_mode == "logs" and ui.logs_enabled


def test_logs_menu_does_nothing_in_process_without_the_ui(monkeypatch):
    tui_app.set_ui(None)
    assert tui.enable_logs(setup=lambda **kw: (_ for _ in ()).throw(AssertionError("must not run"))) is False


# ------------------------------------------------------------------ M (monitor) runs inside the windows
def _fake_system_ui(monkeypatch, status=0):
    ui = _ui(); ui.active = True
    sent, ran = [], []
    monkeypatch.setattr(ui, "emit", lambda k, v="": sent.append((k, v)))
    monkeypatch.setattr(ui, "sync", lambda timeout=1.0: True)
    ui._saved["system"] = lambda cmd: ran.append((cmd, ui.activity, ui.results_mode)) or status
    return ui, sent, ran


def test_command_runs_in_the_final_window_with_stop_control_and_ui_stays_up(monkeypatch):
    ui, sent, ran = _fake_system_ui(monkeypatch, status=3)
    assert ui.run_in_windows("pk -m X", "M · Market monitor", "monitor") == 3
    assert ran == [("pk -m X", "monitor", True)]                   # while it ran: monitor activity, results layout
    assert ("clear", "final") in sent and ("ch", "final") in sent and sent[-1] == ("phase", "command")
    assert ui.activity != "monitor" and not ui._suspended          # controls restored, terminal never handed over
    ui.activity = "monitor"
    assert ui.busy_actions()[0][1] == "Stop monitor  (same as Ctrl+C)" and all(k != "P" for k, _ in ui.busy_actions())


def test_monitor_menu_runs_in_the_windows_and_never_takes_the_terminal(monkeypatch):
    from pkscreener.classes import MainLogic
    ui, sent, ran = _fake_system_ui(monkeypatch)
    tui_app.set_ui(ui)
    classic = []
    monkeypatch.setattr(MainLogic.os, "system", lambda c: classic.append(c))
    MainLogic._handle_monitor_menu("pkscreener")
    assert ran and ran[0][0] == "pkscreener --systemlaunched -a Y -m 'X'" and classic == []


def test_monitor_menu_is_classic_without_the_ui(monkeypatch):
    from pkscreener.classes import MainLogic
    tui_app.set_ui(None)
    classic = []
    monkeypatch.setattr(MainLogic.os, "system", lambda c: classic.append(c))
    monkeypatch.setattr(MainLogic, "sleep", lambda s: None)
    MainLogic._handle_monitor_menu("pkscreener")
    assert classic == ["pkscreener --systemlaunched -a Y -m 'X'"]
    assert tui.run_in_windows("x") is None


def test_monitor_redraws_in_place_inside_the_final_buffer():
    """The dashboard repaints with clear + cursor-up; the Final window must show only the latest frame."""
    from pkscreener.classes.tui.ansi_buffer import AnsiBuffer
    b = AnsiBuffer(max_lines=100)
    b.write("\x1b[H\x1b[2J\x1b[3Jframe1 a\nframe1 b\n")
    b.write("\x1b[2Aframe2 a\nframe2 b\n")
    assert b.snapshot()[:2] == ["frame2 a", "frame2 b"]


# ------------------------------------------------------------------ -m: dashboard fits the window width
@pytest.fixture
def fresh_monitor():
    """MarketMonitor is a process-wide singleton: give each test its own and put the old one back."""
    from pkscreener.classes.MarketMonitor import MarketMonitor
    saved = MarketMonitor.__dict__.get("__shared_instance__")
    if saved is not None:
        del MarketMonitor.__shared_instance__
    yield MarketMonitor
    if "__shared_instance__" in MarketMonitor.__dict__:
        del MarketMonitor.__shared_instance__
    if saved is not None:
        MarketMonitor.__shared_instance__ = saved


def _monitor(cls, n=6, per_row=7):
    mm = _make_monitor(cls, n, per_row)
    mm.beepSync, mm.newArrivalBeeps = True, 0          # no stray beep threads leaking into other tests
    return mm


def _make_monitor(cls, n, per_row):
    return cls(monitors=[f"X:12:{i}" for i in range(n)], maxNumResultsPerRow=per_row,
               maxNumColsInEachResult=6, maxNumRowsInEachResult=4, maxNumResultRowsInMonitor=3)


def _fill(mm):
    import pandas as pd
    for opt in mm.monitors:
        df = pd.DataFrame({"LTP": ["100.5", "200.25"], "%Chng": ["1.2%", "-0.4%"], "52Wk-H": ["120", "230"],
                           "RSI": ["55", "61"], "volume": ["1.2M", "800K"]}, index=["AAAA", "BBBB"])
        df.index.name = "Stock"
        mm.refresh(screen_df=df, screenOptions=opt, chosenMenu="menu", dbTimestamp="t", telegram=False)


def test_dashboard_never_wider_than_the_window_and_wraps_to_more_rows(monkeypatch, capsys, fresh_monitor):
    mm = _monitor(fresh_monitor)
    monkeypatch.setattr(type(mm), "availableWidth", staticmethod(lambda default=180: 100))
    _fill(mm)
    out = capsys.readouterr().out
    widest = max(mm.tableWidth(l) for l in out.splitlines())
    assert widest <= 100
    assert mm.maxNumResultsPerRow < 7                       # fewer per row ...
    rows = {pos[0] for pos in mm.monitorPositions.values()}
    assert len(rows) > 1                                    # ... the rest wrapped into the next row(s)


def test_dashboard_uses_the_room_when_the_window_is_wide(monkeypatch, capsys, fresh_monitor):
    mm = _monitor(fresh_monitor, n=6, per_row=3)
    monkeypatch.setattr(type(mm), "availableWidth", staticmethod(lambda default=180: 400))
    _fill(mm)
    capsys.readouterr()
    assert mm.maxNumResultsPerRow == 3                      # never more than configured
    assert {pos[0] for pos in mm.monitorPositions.values()} == {0, 4}


def test_relayout_keeps_what_every_widget_showed(monkeypatch, capsys, fresh_monitor):
    mm = _monitor(fresh_monitor, n=4, per_row=4)
    monkeypatch.setattr(type(mm), "availableWidth", staticmethod(lambda default=180: 400))
    _fill(mm)
    mm.relayout(2)
    text = " ".join(str(v) for v in mm.monitor_df.values.flatten())
    assert text.count("AAAA") == 4 and text.count("BBBB") == 4     # all four widgets still filled
    assert {tuple(p) for p in mm.monitorPositions.values()} == {(0, 0), (0, 6), (4, 0), (4, 6)}


def test_live_update_redraws_a_widget_without_alerting(monkeypatch, capsys, fresh_monitor):
    mm = _monitor(fresh_monitor, n=2, per_row=2)
    monkeypatch.setattr(type(mm), "availableWidth", staticmethod(lambda default=180: 300))
    alerts = []
    monkeypatch.setattr(mm, "_handleAlertsAndTelegram", lambda *a, **k: alerts.append(1))
    mm.currentMonitorOption()                                # the running scan
    rows = [{"Stock": "LIVE1", "LTP": "10", "%Chng": "1.0%", "52Wk-H": "12", "RSI": "50", "volume": "1000"}]
    assert mm.refreshLive(rows) is True
    assert "LIVE1" in capsys.readouterr().out and alerts == []
    assert mm.refreshLive([]) is False and mm.refreshLive([{"x": 1}]) is False   # bad rows never raise


def test_monitor_mode_merges_live_into_the_final_window(monkeypatch):
    ui = _ui(); ui.active = True; ui.mode = "menu"
    got = []
    ui.monitor_mode, ui.monitor_live_hook = True, lambda rows: got.append(len(rows))
    ui.set_banner(BANNER)
    ui.begin_scan(total=10)
    assert ui.results_mode                                   # top windows stay compact in monitor mode
    ui._live_at = -10
    ui.jit_result({"Stock": "A"}); ui.jit_result({"Stock": "B"})   # second one is throttled
    assert got == [1]
    sent = []
    monkeypatch.setattr(ui, "emit", lambda k, v="": sent.append((k, v)))
    ui.begin_final()
    assert ("clear", "final") not in sent                    # the dashboard survives between scans
    text = _plain(ui)
    assert "Market Monitor" in text and "Live Results" not in text


def test_monitor_mode_results_tables_do_not_touch_the_dashboard(monkeypatch):
    ui = _ui(); ui.active = True
    sent = []
    monkeypatch.setattr(ui, "emit", lambda k, v="": sent.append((k, v)))
    tui_app.set_ui(ui)
    ui.monitor_mode = True
    with tui.results_channel():
        pass
    assert ("ch", "null") in sent and ("ch", "final") not in sent


def test_f3_and_tab_skip_the_hidden_live_window_in_monitor_mode():
    ui = _ui(); ui.active = True; ui.monitor_mode = True
    ui.handle_key("F3")
    assert ui.focus == "final"
    ui.focus = "main"; ui.handle_key("TAB")
    assert ui.focus == "final"


def test_monitor_dashboard_lands_in_the_final_window_fits_and_repaints_in_place(monkeypatch, fresh_monitor):
    import contextlib
    from pkscreener.classes.tui.ansi_buffer import PanelStream
    from pkscreener.classes.tui.router import marker
    ui = _ui(w=120, h=50); ui.active = True; ui.monitor_mode = True
    monkeypatch.setattr(ui, "emit", lambda k, v="": ui.router.write(marker(k, v)))
    tui_app.set_ui(ui)
    ui._pty_size = (30, 100)                                    # what the Final window's pty reports
    mm = _monitor(fresh_monitor)
    stream = PanelStream(ui.router, ui.mark_dirty)
    with contextlib.redirect_stdout(stream):
        _fill(mm)
        first = list(ui.final.snapshot())
        _fill(mm)                                               # a second full cycle repaints, never appends
    lines = ui.final.snapshot()
    assert len(lines) == len(first)
    assert max(mm.tableWidth(l) for l in lines) <= 100          # fits the window: no font change needed
    assert any("X_12_0" in l for l in lines) and ui.cmd.snapshot() == [""]   # nothing leaked into Command
    assert ui.router.channel is None                            # channel released after the repaint


# ---------------------------------------------------------------- monitor: keep, insert, drop
def _one(mm, opt, stocks=("AAAA",)):
    import pandas as pd
    df = pd.DataFrame({"LTP": ["1"] * len(stocks), "%Chng": ["1%"] * len(stocks), "52Wk-H": ["2"] * len(stocks),
                       "RSI": ["50"] * len(stocks), "volume": ["1M"] * len(stocks)}, index=list(stocks))
    df.index.name = "Stock"
    mm.refresh(screen_df=df, screenOptions=opt, chosenMenu="menu", dbTimestamp="t", telegram=False)


def test_monitor_keeps_existing_widgets_and_only_inserts_or_updates(fresh_monitor, capsys):
    mm = _monitor(fresh_monitor, n=4)
    mm.availableWidth = lambda: 200            # independent of the terminal an earlier test left behind
    _one(mm, "X:12:0", ("AAAA",))
    _one(mm, "X:12:2", ("CCCC",))
    assert list(mm.widgets) == ["X:12:0", "X:12:2"]
    assert mm.monitorPositions["X:12:2"] == [0, 6]          # laid out over filled scans only, no gap
    _one(mm, "X:12:1", ("BBBB",))                           # takes the next place; nobody else moves
    assert list(mm.monitorPositions) == ["X:12:0", "X:12:2", "X:12:1"]
    assert mm.monitorPositions["X:12:2"] == [0, 6] and mm.monitorPositions["X:12:1"] == [0, 12]
    _one(mm, "X:12:0", ("ZZZZ",))                           # updated; the others stay
    out = capsys.readouterr().out
    assert "ZZZZ" in out and "BBBB" in out and "CCCC" in out


def test_monitor_scan_with_no_results_gets_no_widget_and_loses_a_live_one(fresh_monitor, capsys):
    import pandas as pd
    mm = _monitor(fresh_monitor, n=3)
    _one(mm, "X:12:0")
    mm.refresh(screen_df=pd.DataFrame(), screenOptions="X:12:1", chosenMenu="m", dbTimestamp="t")
    assert list(mm.widgets) == ["X:12:0"]                   # empty final result: never rendered
    _one_live = pd.DataFrame({"LTP": ["1"], "%Chng": ["1%"], "52Wk-H": ["2"], "RSI": ["5"], "volume": ["1"]},
                             index=["LIVE"])
    _one_live.index.name = "Stock"
    mm.refresh(screen_df=_one_live, screenOptions="X:12:2", chosenMenu="m", dbTimestamp="t", live=True)
    assert "X:12:2" in mm.widgets
    mm.refresh(screen_df=None, screenOptions="X:12:2", chosenMenu="m", dbTimestamp="t")   # finished empty
    assert list(mm.widgets) == ["X:12:0"]
    assert "LIVE" not in mm.monitor_df.to_string()


def test_monitor_with_no_filled_scan_prints_no_empty_grid(fresh_monitor, capsys):
    import pandas as pd
    mm = _monitor(fresh_monitor, n=3)
    mm.refresh(screen_df=pd.DataFrame(), screenOptions="X:12:0", chosenMenu="m", dbTimestamp="t")
    assert capsys.readouterr().out.strip() == "" and mm.widgets == {}


def test_buffer_set_text_replaces_everything_in_one_step():
    from pkscreener.classes.tui.ansi_buffer import AnsiBuffer
    b = AnsiBuffer()
    b.write("old 1\nold 2\nold 3\n")
    b.set_text("new 1\nnew 2")
    assert b.snapshot(stable=True) == ["new 1", "new 2"]
    b.set_text("")
    assert b.snapshot() == [""]


def test_monitor_dashboard_survives_everything_a_new_scan_does_to_the_windows(monkeypatch, fresh_monitor):
    import contextlib
    from pkscreener.classes.tui.ansi_buffer import PanelStream
    from pkscreener.classes.tui.router import marker
    ui = _ui(w=120, h=50); ui.active = True; ui.monitor_mode = True
    monkeypatch.setattr(ui, "emit", lambda k, v="": ui.router.write(marker(k, v)))
    tui_app.set_ui(ui)
    ui._pty_size = (30, 100)
    mm = _monitor(fresh_monitor, n=3)
    stream = PanelStream(ui.router, ui.mark_dirty)
    with contextlib.redirect_stdout(stream):
        _one(mm, "X:12:0", ("AAAA",)); _one(mm, "X:12:1", ("BBBB",))
    shown = list(ui.final.snapshot())
    assert any("AAAA" in l for l in shown)
    # what the start of the next scan / cycle does: new scan, banner clears, stray clears and ANSI resets
    ui.begin_scan(100)
    ui.router.write(marker("clear", "cmd") + marker("clear", "main") + "\x1b[2J\x1bc\x1b[1A\x1b[2K" * 5)
    assert ui.final.snapshot() == shown
    # even if something does empty the window, the next paint puts the dashboard back
    ui.final.clear()
    ui.render()
    assert ui.final.snapshot() == shown
    assert ui.router.channel is None and ui.cmd.snapshot() == [""]




# ---------------------------------------------------------------- focus, arrivals, tooltips, theme
def _grid(fresh_monitor, n=4, beeps=0):
    mm = _monitor(fresh_monitor, n=n)
    mm.beepSync, mm.newArrivalBeeps = True, beeps
    return mm


def test_config_defaults_for_focus_alert_beeps_and_background():
    from pkscreener.classes.ConfigManager import tools
    t = tools()
    assert (t.monitorAutoFocusLatestWidget, t.monitorAlertOnNewArrivals, t.monitorNewArrivalBeeps,
            t.monitorNewArrivalBlinkSeconds, t.consoleBackground) == (True, True, 3, 5, "black")


def test_empty_cells_are_blank_and_only_widgets_with_results_have_a_grid(fresh_monitor):
    mm = _grid(fresh_monitor)
    _one(mm, "X:12:0", ("AAAA", "BBBB", "CCCC"))
    _one(mm, "X:12:2", ("DDDD",))                          # shorter widget next to a taller one
    text = mm._renderGrid("X:12:2")
    plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
    assert "X_12_1" not in plain and "X_12_3" not in plain          # no widget, no grid
    lines = plain.splitlines()
    assert all(not l.endswith(" ") for l in lines)                  # nothing is drawn for empty cells
    below = [l for l in lines if "BBBB" in l][0]
    assert below.count("|") == 7 and below == below.rstrip()        # only the tall widget's own cells are drawn
    assert "nan" not in plain.lower()


def test_latest_widget_gets_a_thick_border_and_a_span_and_the_setting_turns_it_off(fresh_monitor):
    mm = _grid(fresh_monitor)
    _one(mm, "X:12:0", ("AAAA",))
    _one(mm, "X:12:1", ("BBBB", "CCCC"))
    text = mm._renderGrid("X:12:1")
    assert "━" in text and "┃" in text
    span = mm.latestSpan
    assert span["top"] == 0 and span["bottom"] == 6 and 0 < span["left"] < span["right"]
    heavy_rows = [l for l in text.splitlines() if "┃" in l]
    assert len(heavy_rows) == 3                                     # header + its two stocks
    mm.focusLatest = False
    assert "━" not in mm._renderGrid("X:12:1") and mm.latestSpan is None


def test_new_arrivals_blink_and_beep_once_per_batch_and_the_setting_turns_it_off(fresh_monitor, monkeypatch):
    rung = []
    mm = _grid(fresh_monitor, beeps=3)
    monkeypatch.setattr("pkscreener.classes.tui.bell", lambda: rung.append(1) or True)
    monkeypatch.setattr("time.sleep", lambda s: None)
    _one(mm, "X:12:0", ("AAAA",))
    assert len(rung) == 3
    assert "AAAA" in mm._blinking("X:12:0")
    assert "\x1b[5m" in "".join(mm.monitor_df.astype(str).values.ravel())     # the row is marked blinking
    mm.lastBeepAt = 0
    _one(mm, "X:12:0", ("AAAA",))                                             # nothing new: silent, no new blink
    assert len(rung) == 3
    mm.lastBeepAt = 0
    _one(mm, "X:12:0", ("AAAA", "NEWW"))
    assert len(rung) == 6 and "NEWW" in mm._blinking("X:12:0")
    mm.alertNewArrivals = False
    mm.lastBeepAt = 0
    _one(mm, "X:12:0", ("AAAA", "NEWW", "ZZZZ"))
    assert len(rung) == 6 and "ZZZZ" not in mm._blinking("X:12:0")


def test_blink_phase_is_reverse_video_then_plain(monkeypatch):
    from pkscreener.classes.tui.panels import ScrollView
    raw = "\x1b[5mrow\x1b[0m\x1b[5m x\x1b[25m"
    assert ScrollView._blinked(raw, True).count("\x1b[7m") == 2
    assert "\x1b[5m" not in ScrollView._blinked(raw, False) and "\x1b[7m" not in ScrollView._blinked(raw, False)
    assert "\x1b[5m" not in ScrollView._blinked(raw, None)


def test_dashboard_scrolls_the_latest_widget_into_view():
    ui = _ui(w=120, h=40); ui.monitor_mode = True
    st = ui.scroll["final"]
    st.height, st.width, st.top, st.hscroll = 10, 50, 0, 0
    ui.set_dashboard("\n".join(f"line {i}" for i in range(100)), span={"top": 40, "bottom": 48, "left": 120, "right": 160})
    assert st.top == 39 and 111 <= st.hscroll <= 120 and 120 >= st.hscroll
    ui.set_dashboard("\n".join(f"line {i}" for i in range(100)), span={"top": 2, "bottom": 5, "left": 0, "right": 30})
    assert st.top == 2 and st.hscroll == 0


def test_scan_code_descriptions():
    from pkscreener.classes.tui import scandesc
    p = scandesc.describe("P_1_1_12")
    assert "Predefined scan #1" in p and "Nifty (All Stocks)" in p and "Steps:" in p
    x = scandesc.describe("X_12_1")
    assert "Nifty (All Stocks)" in x and "Probable Breakouts" in x
    assert scandesc.describe("hello") is None and scandesc.describe("P_1_9999_12") is None
    assert scandesc.code_at("|P_1_1_12|LTP", 3) == "P_1_1_12" and scandesc.code_at("|P_1_1_12|LTP", 12) is None


def test_hovering_a_scan_code_shows_a_tooltip_and_leaving_it_hides_it(monkeypatch):
    ui = _ui(w=140, h=45); ui.active = True; ui.monitor_mode = True
    ui.final.set_text("  header\n|P_1_1_12|LTP|Ch%|\n|AAAA|1|2|")
    _plain(ui)                                                    # drawing it reports what is on screen
    m = ui._geometry()
    y = 3 + m["top_h"] + 1 + 1                                    # inside the border, second line
    ui.handle_key(f"MOUSE:35:{2 + 3 + 1}:{y + 1}:M")
    assert ui.tooltip and ui.tooltip["lines"][0] == "P_1_1_12" and "Predefined scan #1" in ui.tooltip["lines"][1]
    out = _plain(ui)
    assert "Predefined scan #1" in out
    ui.handle_key(f"MOUSE:35:{2 + 30}:{y + 1}:M")                 # moved off the code
    assert ui.tooltip is None
    ui.handle_key(f"MOUSE:35:{2 + 3 + 1}:{y + 1}:M")
    ui.handle_key("DOWN")                                          # any key hides it
    assert ui.tooltip is None


def test_theme_black_by_default_and_readable_on_other_backgrounds():
    from pkscreener.classes.tui import theme
    # the background is always forced to black, whatever is configured
    for name in ("black", "white", "#001f3f", "nonsense"):
        assert theme.parse_background(name) == (0, 0, 0)
    for bg in ((0, 0, 0), (255, 255, 255), (0, 31, 63), (200, 200, 200)):
        for fg in ((255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 0, 0), (100, 100, 100), (0, 0, 255)):
            fixed = theme.ensure_contrast(fg, bg)
            assert theme.contrast(fixed, bg) >= theme.MIN_CONTRAST - 0.01
    assert theme.ensure_contrast((255, 255, 255), (0, 0, 0)) == (255, 255, 255)          # readable: untouched


def test_themed_on_black_keeps_the_original_trade_colours():
    from rich.style import Style
    from pkscreener.classes.tui import theme
    th = theme.Themed(None, theme.parse_background("white"))   # forced to black
    for name in ("red", "green", "yellow", "bright_red", "dark_orange"):
        st = Style(color=name)
        assert th.adjust(st).color == st.color
    assert th.adjust(Style(color="red", dim=True)).dim


def test_themed_render_paints_the_background_and_fixes_unreadable_text():
    from rich.console import Console
    from rich.text import Text
    from pkscreener.classes.tui import theme
    for bg_name, ok in (("black", None), ("white", True)):
        buf = io.StringIO()
        Console(file=buf, force_terminal=True, width=20, color_system="truecolor").print(
            theme.Themed(Text("hello", style="bold bright_yellow"), theme.parse_background(bg_name)))
        out = buf.getvalue()
        assert "48;2;" in out                                        # explicit background everywhere
        if ok:
            assert "bright_yellow" not in out and "38;2;255;255;0" not in out   # pure yellow is not left on white


def test_classic_console_colour_codes_are_remapped_on_a_light_background():
    from pkscreener.classes.tui import theme
    out = theme.ansi_remap("\x1b[93mwarn\x1b[0m \x1b[97mwhite\x1b[0m \x1b[30;47mhigh\x1b[0m", (255, 255, 255))
    assert "\x1b[93m" not in out and "\x1b[97m" not in out and "\x1b[30;47m" in out
    assert theme.ansi_remap("plain", (255, 255, 255)) == "plain"


def test_blink_duration_is_configurable_and_reported_to_the_window(fresh_monitor):
    mm = _grid(fresh_monitor)
    mm.blinkSeconds = 2
    _one(mm, "X:12:0", ("AAAA",))
    assert 0 < mm._blinkRemaining() <= 2
    mm.blinkSeconds = 0
    _one(mm, "X:12:0", ("AAAA", "BBBB"))
    assert "BBBB" not in mm._blinking("X:12:0")                  # 0 seconds: it never blinks


def test_runner_runs_never_blink_or_beep_and_skip_the_fitting(fresh_monitor, monkeypatch):
    rung = []
    monkeypatch.setenv("RUNNER", "1")
    mm = _grid(fresh_monitor, beeps=3)
    monkeypatch.setattr("pkscreener.classes.tui.bell", lambda: rung.append(1) or True)
    _one(mm, "X:12:0", ("AAAA",))
    assert rung == [] and mm._blinkRemaining() == 0 and mm._blinking() == set()
    calls = []
    real = mm._tabulate
    monkeypatch.setattr(mm, "_tabulate", lambda *a, **k: calls.append(1) or real(*a, **k))
    mm.fitToWidth("X:12:0", [], [])
    assert len(calls) == 1                                       # one render, no width-fitting passes


def test_widgets_never_overwrite_each_other_whatever_order_their_results_arrive_in(fresh_monitor):
    mm = _monitor(fresh_monitor, n=8, per_row=2)               # four rows of widgets
    for i in (6, 1, 7, 0, 5, 3, 2, 4):                          # arrival order is not grid order
        _one(mm, f"X:12:{i}", tuple(f"S{i}R{j}" for j in range(1 + i % 5)))
    for opt, data in mm.widgets.items():
        row, col = mm.monitorPositions[opt]
        i = opt.split(":")[-1]
        assert f"X_12_{i}" in str(mm.monitor_df.iloc[row, col])
        for j in range(len(data)):
            assert f"S{i}R{j}" in str(mm.monitor_df.iloc[row + 1 + j, col])
    plain = re.sub(r"\x1b\[[0-9;]*m", "", mm._renderGrid("X:12:4"))
    first = [6, 1, 7, 0, 5, 3, 2, 4]                         # grid order = arrival order
    assert all(f"X_12_{i}" in plain for i in first)
    assert [mm.monitorPositions[f"X:12:{i}"] for i in first] == [[r * 4, c * 6] for r in range(4) for c in range(2)]


def test_any_number_of_scans_can_be_monitored(fresh_monitor):
    mm = fresh_monitor(monitors=[f"X:12:{i}" for i in range(40)], maxNumResultsPerRow=3, maxNumColsInEachResult=6,
                       maxNumRowsInEachResult=10, maxNumResultRowsInMonitor=2)
    mm.beepSync, mm.newArrivalBeeps = True, 0
    assert len(mm.monitors) == 40                              # not cut to rows x widgets-per-row
    _one(mm, "X:12:39", ("LAST",))
    assert "X:12:39" in mm.widgets and "LAST" in mm._renderGrid("X:12:39")


def test_a_widget_never_moves_when_later_results_arrive_or_content_widths_change(fresh_monitor):
    mm = _monitor(fresh_monitor, n=9, per_row=7)
    mm.availableWidth = lambda: 120
    seen, seen_per_row = {}, None
    for step, i in enumerate((5, 2, 8, 0, 7, 1, 6, 3, 4)):    # arbitrary completion order
        names = tuple(("LONGNAME%d" % j if step % 2 else "S%d" % j) for j in range(1 + step % 4))
        _one(mm, f"X:12:{i}", names)                           # content width changes every refresh
        mm.fitToWidth(f"X:12:{i}", [], [])
        if mm.maxNumResultsPerRow == seen_per_row:             # same row width: nobody may have moved
            for opt, pos in seen.items():
                assert mm.monitorPositions[opt] == pos, (step, opt)
        seen = {o: list(p) for o, p in mm.monitorPositions.items()}
        seen_per_row = mm.maxNumResultsPerRow


def test_widgets_per_row_does_not_flip_flop_while_nothing_but_the_content_changes(fresh_monitor):
    mm = _monitor(fresh_monitor, n=6, per_row=6)
    for i in range(6):
        _one(mm, f"X:12:{i}", ("AAAA",))
    mm.fitToWidth("X:12:5", [], [], width=60)                  # narrow: some widgets per row
    shrunk = mm.maxNumResultsPerRow
    assert shrunk < 6
    counts = set()
    for k in range(6):
        _one(mm, "X:12:0", ("A" * (2 + 3 * (k % 2)),))         # this widget gets narrower, then wider...
        mm.fitToWidth("X:12:0", [], [], width=60)
        counts.add(mm.maxNumResultsPerRow)
    assert max(counts) <= shrunk                                # never grows back on its own
    mm.fitToWidth("X:12:0", [], [], width=400)                  # a wider window: now it may
    assert mm.maxNumResultsPerRow > shrunk


def test_tooltips_work_on_the_scan_codes_in_the_widget_headers_of_the_monitor(monkeypatch, fresh_monitor):
    import contextlib
    from pkscreener.classes.tui import scandesc
    ui = _ui(w=180, h=50); ui.active = True; ui.monitor_mode = True
    tui_app.set_ui(ui)
    ui._pty_size = (30, 170)
    mm = fresh_monitor(monitors=["X:12:1", "X:12:9:2.5", "X:12:1:>|X:0:31:>"], maxNumResultsPerRow=3,
                       maxNumColsInEachResult=6, maxNumRowsInEachResult=10, maxNumResultRowsInMonitor=1)
    mm.beepSync, mm.newArrivalBeeps = True, 0
    mm.availableWidth = lambda: 170
    for opt in mm.monitors:
        _one(mm, opt, ("AAAA", "BBBB"))
    _plain(ui, w=180, h=50)                                      # draw it: the window reports what is on screen
    visible = [strip(l) for l in ui._final_visible]
    header = next(i for i, l in enumerate(visible) if "X_12_1" in l)
    m = ui._geometry()
    code_col = visible[header].index("X_12_1")
    y = 3 + m["top_h"] + 1 + header                              # 0-based screen row of that line
    ui.handle_key(f"MOUSE:35:{code_col + 2 + 1}:{y + 1}:M")      # 1-based SGR coordinates
    assert ui.tooltip and ui.tooltip["lines"][0] == "X_12_1"
    assert "Nifty (All Stocks)" in " ".join(ui.tooltip["lines"])
    assert "Nifty (All Stocks)" in _plain(ui, w=180, h=50)       # and it is drawn over the dashboard
    # the next widget in the same row, and a header that is not on the first screen column
    other = visible[header].index("X_12_9")
    ui.handle_key(f"MOUSE:35:{other + 2 + 2}:{y + 1}:M")
    assert ui.tooltip and ui.tooltip["lines"][0].startswith("X_12_9")
    ui.handle_key(f"MOUSE:35:{code_col + 2 + 20}:{y + 2}:M")     # a stock row: nothing to explain
    assert ui.tooltip is None
    assert scandesc.describe("X:12:9:2.5") == scandesc.describe("X_12_9_2.5") is not None


def strip(text):
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


# ------------------------------------------------------------------ -m: unattended prompts, chained scans
def test_monitor_answers_scan_prompts_with_their_defaults_once_a_scan_runs(fresh_monitor):
    mm = _monitor(fresh_monitor)
    assert mm.defaultAnswer("  [+] Enter Min RSI value (Default=55): ") is NotImplemented   # login etc.: a person answers
    mm.currentMonitorOption()                                        # the first scan starts
    assert mm.defaultAnswer("\x1b[93m  [+] Enter Min RSI value (Default=55): \x1b[0m") == ""     # => `input() or 55`
    assert mm.defaultAnswer("  [+] Enter Max RSI value (Default=68): ") == ""
    for _ in range(3):                                               # the same question again and again ...
        mm.defaultAnswer("  [+] Select Option:")
    with pytest.raises(EOFError):                                    # ... is a loop that needs a real answer: end the scan
        mm.defaultAnswer("  [+] Select Option:")
    assert mm.defaultAnswer("  [+] Select Option:") == ""           # and the monitor carries on with the next scan


def test_tui_input_in_monitor_mode_does_not_wait_for_the_user():
    ui = _ui(); ui.active = True; ui.monitor_mode = True
    asked = []
    ui.monitor_prompt_hook = lambda prompt: asked.append(prompt) or ""
    assert ui.input("  [+] Enter Min Volume ratio value (Default = 2.5): ") == ""     # returns at once, no Command prompt
    assert asked and ui.mode != "text" and ui.text is None
    ui.monitor_prompt_hook = lambda prompt: NotImplemented                              # before the first scan: normal
    import threading
    t = threading.Thread(target=lambda: ui.input("Enter OTP: "), daemon=True); t.start()
    t.join(0.3)
    assert t.is_alive()                                                                 # a person is asked, as usual


def test_only_the_last_scan_of_a_chain_streams_live_into_its_widget(fresh_monitor):
    mm = _monitor(fresh_monitor)
    mm.activeOption = "X:12:9:2.5:>|X:0:31:>|X:0:27:"
    assert mm.activeStages() == 3 and _monitor(fresh_monitor).activeStages() >= 1
    ui = _ui(); ui.active = True; ui.mode = "menu"
    got = []
    ui.monitor_mode, ui.monitor_live_hook, ui.monitor_stages_hook = True, lambda rows: got.append(len(rows)), lambda: 3
    ui.begin_scan(total=10)                                  # step 1 of 3
    ui._live_at = -10; ui.jit_result({"Stock": "A"})
    assert got == []                                         # candidates for the next step: not the result
    ui._in_pipe = True
    ui.begin_scan(total=10); ui.begin_scan(total=10)         # step 3 of 3
    assert ui._pipe_stages == 3
    ui._live_at = -10; ui.jit_result({"Stock": "B"})
    assert got == [1]


# ------------------------------------------------------------------ tooltips: settings in words, short-code glossary
def test_scan_settings_are_explained_in_words():
    from pkscreener.classes.tui import scandesc
    vol = scandesc.describe("X_12_9_2.5")
    assert "Volume gainers" in vol and "volume at least 2.5x the average of the previous 7 sessions" in vol and "settings:" not in vol
    patt = scandesc.describe("X_12_7_4")
    assert "VCP (Volatility Contraction Pattern)" in patt
    assert "Moving Average Signals; MA-Support" in scandesc.describe("X_12_7_9_1_1")
    conf = scandesc.describe("X:12:7:3:0.008:4")
    assert "within 0.8% of each other" in conf and "Super-Confluence" in conf
    assert "Hammer" in scandesc.describe("X_12_7_7_4") and "Sell" in scandesc.describe("X_12_6_7_2")
    assert "RSI between 60 and 90" in scandesc.describe("X_12_5_60_90")
    assert "on 15m candles" in scandesc.describe("X:14:7:4:i 15m:")
    assert "Net Ownership Increased" in scandesc.describe("X_12_21_3")
    steps = scandesc.describe("P_1_14_12")                        # a piped scan explains every step's settings
    assert "VCP (Mark Minervini)" in steps and "MA-Support" in steps


def test_glossary_explains_short_codes_and_headers_not_plain_values():
    from pkscreener.classes.tui import glossary
    line = "| RELIANCE | 2500 | BO: 2510.5 R: 2520 | 8.5x | Strong Up | Buy-NR4 | T:\u25b2 | Bullish |"
    expect = {"BO:": "BO / R", "2510.5": "BO / R", "8.5x": "Volume ratio", "Strong Up": "Trend: up", "NR4": "NRx",
              "T:\u25b2": "Trend arrows", "Bullish": "MA-Signal"}
    for token, title in expect.items():
        found = glossary.entry_at(line, line.index(token) + 1)
        assert found and found[0] == title, token
    ratio_tip = glossary.entry_at(line, line.index("8.5x"))[1]
    assert "8.5x" in ratio_tip and "previous 7 sessions" in ratio_tip and "20" not in ratio_tip   # validateVolume: iloc[1:8]
    assert "previous 7 sessions" in glossary.entry_at("|Vol|", 2)[1]
    assert glossary.entry_at(line, line.index("RELIANCE")) is None and glossary.entry_at(line, line.index("2500")) is None
    head = "|LTP|Ch%|52WkH|RSI/i|Vol|"
    for token, title in (("LTP", "LTP"), ("Ch%", "Ch% / %Chng"), ("52WkH", "52WkH"), ("RSI/i", "RSI/i"), ("Vol", "Volume (ratio)")):
        assert glossary.entry_at(head, head.index(token) + 1)[0] == title
    assert glossary.entry_at("Scan: Bullish Inside Bar Pattern", 10) is None     # menu text is not a table cell


def test_hovering_a_short_code_or_header_shows_its_glossary_tooltip():
    ui = _ui(w=140, h=45); ui.active = True; ui.monitor_mode = True
    ui.final.set_text("  header\n|Stock|LTP|Ch%|Vol|BO: 10.5 R: 11|\n|AAAA|1|2|3.5x|x|")
    _plain(ui)
    m = ui._geometry()
    y = 3 + m["top_h"] + 1 + 1
    line = "|Stock|LTP|Ch%|Vol|BO: 10.5 R: 11|"
    ui.handle_key(f"MOUSE:35:{2 + line.index('BO:') + 1}:{y + 1}:M")
    assert ui.tooltip and ui.tooltip["lines"][0] == "BO / R" and "breakout level" in " ".join(ui.tooltip["lines"])
    ui.handle_key(f"MOUSE:35:{2 + line.index('Ch%') + 1}:{y + 1}:M")
    assert ui.tooltip["lines"][0] == "Ch% / %Chng"
    ui.handle_key(f"MOUSE:35:{2 + line.index('Stock')}:{y + 2}:M")                   # a cell value: nothing
    assert ui.tooltip is None or ui.tooltip["lines"][0] != "BO / R"


# ------------------------------------------------------------------ banner flag, logging, monitor from the menu
def test_banner_is_off_by_default_and_follows_the_config_flag(monkeypatch):
    from pkscreener.classes import ConfigManager
    from pkscreener.classes.ConsoleUtility import PKConsoleTools
    cfg = ConfigManager.tools()
    monkeypatch.setattr(cfg, "showBanner", False, raising=False)
    assert PKConsoleTools.bannerEnabled() is False
    monkeypatch.setattr(cfg, "showBanner", True, raising=False)
    assert PKConsoleTools.bannerEnabled() is True


def test_classic_clear_screen_prints_no_banner_unless_enabled(monkeypatch):
    from unittest import mock
    from pkscreener.classes.ConsoleUtility import PKConsoleTools
    printed = []
    out = mock.MagicMock()
    out.enableMultipleLineOutput = True
    out.lines = 3
    out.printOutput.side_effect = lambda *a, **k: printed.append(a)
    monkeypatch.setattr("pkscreener.classes.ConsoleUtility.OutputControls", lambda *a, **k: out)
    monkeypatch.setattr(PKConsoleTools, "_clearTerminal", staticmethod(lambda: None))
    monkeypatch.setattr(PKConsoleTools, "_setTerminalColors", staticmethod(lambda: None))
    monkeypatch.setattr("pkscreener.classes.ConsoleUtility.marketStatus", lambda *a, **k: "STATUS")
    # getArtText is imported inside the function, so patch it where it is defined
    monkeypatch.setattr("pkscreener.classes.ArtTexts.getArtText", lambda *a, **k: "ART")
    for env in ("timeit", "RUNNER"):
        monkeypatch.delenv(env, raising=False)
    monkeypatch.delenv("PKDevTools_Default_Log_Level", raising=False)
    monkeypatch.setattr(PKConsoleTools, "bannerEnabled", staticmethod(lambda: False))
    PKConsoleTools.clearScreen(clearAlways=True)
    assert not printed
    monkeypatch.setattr(PKConsoleTools, "bannerEnabled", staticmethod(lambda: True))
    PKConsoleTools.clearScreen(clearAlways=True)
    assert printed and "ART" in printed[0][0]


def test_menu_m_queues_the_monitor_in_process_instead_of_a_child_process(monkeypatch):
    from types import SimpleNamespace
    from unittest import mock
    from pkscreener.classes import MainLogic, tui
    args = SimpleNamespace(pending_monitor=False)
    monkeypatch.setattr(tui, "is_active", lambda: True)
    monkeypatch.setattr(MainLogic, "PKAnalyticsService", mock.MagicMock())
    ran = mock.MagicMock()
    monkeypatch.setattr(tui, "run_in_windows", ran)
    monkeypatch.setattr(MainLogic.os, "system", ran)
    MainLogic._handle_monitor_menu("pkscreener", args)
    assert args.pending_monitor is True and not ran.called


def test_queue_monitor_needs_the_ui_and_clear_monitor_mode_restores_the_windows(monkeypatch):
    from types import SimpleNamespace
    from pkscreener.classes import tui
    args = SimpleNamespace(pending_monitor=False)
    monkeypatch.setattr(tui, "is_active", lambda: False)
    assert tui.queue_monitor(args) is False and args.pending_monitor is False
    ui = PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=160, height=50),
               use_threads=False, persist_layout=False)
    ui.active = True
    tui.set_ui(ui)
    try:
        tui.set_monitor_mode(lambda rows: None)
        assert ui.monitor_mode and ui.results_mode
        tui.clear_monitor_mode()
        assert not ui.monitor_mode and not ui.results_mode and ui.monitor_live_hook is None
    finally:
        tui.set_ui(None)


def test_activate_logging_is_quiet_and_sets_debug_env(monkeypatch):
    from pkscreener.classes import tui
    seen = {}
    monkeypatch.delenv("PK_DEBUG_ALL", raising=False)
    monkeypatch.delenv("PK_LOG_LEVEL", raising=False)
    tui.activate_logging(setup=lambda **kw: seen.update(kw))
    assert seen == {"should_log": True, "trace": False, "quiet": True}
    import os
    assert os.environ["PK_DEBUG_ALL"] == "1" and os.environ["PK_LOG_LEVEL"] == "10"
    monkeypatch.delenv("PK_DEBUG_ALL"); monkeypatch.delenv("PK_LOG_LEVEL")
