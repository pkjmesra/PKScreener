"""Remembered window sizes, the compact results banner and the silent analytics collectors.
No network, no real config/disk (tmp files only), no terminal."""
from unittest.mock import patch
import io
import json
import threading
from types import SimpleNamespace

import pytest
from rich.console import Console

from pkscreener.classes import AnalyticsCollectors as collect
from pkscreener.classes.tui import layout_prefs
from pkscreener.classes.tui.app import PKTui


def _ui(path=None, persist=True):
    return PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=160, height=50),
                 use_threads=False, persist_layout=persist, layout_path=str(path) if path else None)


# ------------------------------------------------------------------ layout_prefs
def test_sanitize_drops_bad_and_out_of_range_values():
    assert layout_prefs.sanitize({"cmd_w": 60, "main_frac": 0.4, "top_h_scan": 14, "top_h_results": 9}) == \
        {"cmd_w": 60, "main_frac": 0.4, "top_h_scan": 14, "top_h_results": 9}
    assert layout_prefs.sanitize({"cmd_w": 2, "main_frac": 5, "top_h_scan": "x", "top_h_results": True, "zzz": 1}) == {}
    assert layout_prefs.sanitize(["not", "a", "dict"]) == {}


def test_save_load_roundtrip_and_failures_are_silent(tmp_path):
    f = tmp_path / "sub" / "layout.json"
    assert layout_prefs.save({"cmd_w": 50, "main_frac": 0.3}, str(f))
    assert layout_prefs.load(str(f)) == {"cmd_w": 50, "main_frac": 0.3}
    f.write_text("{corrupt")
    assert layout_prefs.load(str(f)) == {}
    assert layout_prefs.load(str(tmp_path / "missing.json")) == {}
    blocker = tmp_path / "file"; blocker.write_text("x")
    assert layout_prefs.save({"cmd_w": 50}, str(blocker / "x.json")) is False     # a folder cannot be created: no raise


# ------------------------------------------------------------------ the UI remembers sizes
def test_user_sizes_survive_a_relaunch(tmp_path):
    f = tmp_path / "l.json"
    ui = _ui(f)
    ui._geom = ui.metrics(160, 50)
    ui.focus = "cmd"; ui.handle_key("MRIGHT")           # wider Command window
    ui.focus = "main"; ui.handle_key("MRIGHT")          # moved the Banner|Live split
    ui.handle_key("MDOWN")                               # taller top windows (scan phase)
    saved = json.loads(f.read_text())
    assert {"cmd_w", "main_frac", "top_h_scan"} <= set(saved)
    again = _ui(f)                                       # "re-launch"
    assert again.cmd_w_user == saved["cmd_w"] and again.main_user_sized and again.main_frac == saved["main_frac"]
    assert again.top_h_user == saved["top_h_scan"]


def test_an_automatic_height_differs_per_phase_but_a_user_resize_holds_for_the_session(tmp_path):
    ui = _ui(tmp_path / "l.json")
    assert ui.top_h_user is None
    ui.begin_final()
    assert ui.results_mode and ui.top_h_user is None     # nothing chosen: results use their own automatic height
    ui.top_h_user = 20                                   # the user resizes ...
    ui.begin_scan(10)
    assert ui.top_h_user == 20                           # ... and neither a scan
    ui.begin_final()
    assert ui.top_h_user == 20                           # ... nor arriving results change it


def test_a_user_resize_freezes_every_window_size_for_the_session():
    ui = _ui(persist=False); ui.active = True; ui.mode = "menu"; ui.side_visible = True
    ui.handle_key("F4"); ui.handle_key("MUP")            # resize the Final window
    m = ui._geometry()
    ui.mode = "busy"; ui._geom = None                    # a scan starts: the command window used to shrink to 30
    assert ui._geometry()["cmd_w"] == m["cmd_w"]
    ui.begin_scan(5); ui.begin_final()
    g = ui._geometry()
    assert g["top_h"] == 4                               # Final is focused: the command window shows two lines
    ui.focus = "cmd"; ui._geom = None                    # back to the command window: the user's size returns
    g = ui._geometry()
    assert (g["top_h"], g["cmd_w"], g["main_w"]) == (m["top_h"], m["cmd_w"], m["main_w"])


def test_debug_live_window_is_hidden_at_launch_opened_only_while_busy_and_never_remembered(tmp_path):
    path = tmp_path / "l.json"
    ui = _ui(path)
    assert not ui.side_shown() and "side" not in ui._windows()
    assert ui._geometry()["side_w"] == 0                 # its room goes to Banner/Progress
    ui.mode = "menu"
    ui.set_side_visible(True)
    assert not ui.side_shown()                           # nothing to watch at a prompt: refused
    ui.mode = "busy"; ui.activity = "scan"
    ui._run_action("D")                                  # Show from the busy controls
    assert ui.side_shown() and "side" in ui._windows()
    assert "side_visible" not in layout_prefs.load(str(path))
    assert not _ui(path).side_shown()                    # hidden again at the next launch
    ui.focus = "side"; ui.side_mode = "jit"
    ui.handle_key("ENTER")                               # Enter in the focused window flips Live <-> Debug
    assert ui.side_mode == "logs"
    ui.handle_key("ENTER")
    assert ui.side_mode == "jit"


def test_the_window_stays_open_until_the_next_prompt_then_closes():
    ui = _ui(persist=False); ui.active = True
    ui.mode = "busy"; ui.set_side_visible(True)
    ui.begin_final()                                     # results are being printed: still open
    assert ui.side_shown()
    ui.pending_menu = None
    import threading
    t = threading.Thread(target=lambda: ui.input("  [+] Select option: "), daemon=True); t.start()
    import time
    deadline = time.time() + 5
    while ui.mode not in ("text", "menu") and time.time() < deadline:     # input() first waits for the output sync
        time.sleep(0.02)
    assert not ui.side_shown()                           # the next prompt closed it
    ui._answers.put("x"); t.join(2)


def test_input_window_is_sized_to_its_question_within_half_the_width_and_40_percent_of_the_height():
    from types import SimpleNamespace as NS
    ui = _ui(persist=False); ui.mode = "menu"
    from pkscreener.classes.tui.menu_model import MenuItem, MenuList
    ui.menu = MenuList([MenuItem("1", "Trend"), MenuItem("2", "Breakout")], title="Choose")
    m = ui.metrics(200, 60)
    assert m["cmd_w"] < 100                              # just wide enough for the options, not half the screen
    assert m["top_h"] <= int(60 * 0.40)
    ui.cmd_w_user = 70                                   # what the user last chose wins
    ui._cmd_manual = True
    assert ui.metrics(200, 60)["cmd_w"] == 70


def test_the_command_window_is_wide_enough_for_every_menu_option():
    ui = _ui(persist=False); ui.mode = "menu"
    label = "An unusually long menu option label that must stay readable"
    from pkscreener.classes.tui.menu_model import MenuItem, MenuList
    ui.menu = MenuList([MenuItem("X", label)])
    assert ui.metrics(200, 50)["cmd_w"] >= len(label) + 8 + 4
    ui.cmd_w_user, ui._cmd_manual = 35, True             # the user's setting overrides
    assert ui.metrics(200, 50)["cmd_w"] == 35


def test_no_persistence_without_opt_in_keeps_tests_off_the_disk(tmp_path, monkeypatch):
    monkeypatch.setenv(layout_prefs.ENV_PATH, str(tmp_path / "must_not_exist.json"))
    ui = _ui(persist=False)
    ui.cmd_w_user = 50; ui.save_layout()
    assert not (tmp_path / "must_not_exist.json").exists()


def test_a_new_banner_no_longer_overrides_the_users_banner_live_split():
    ui = _ui(persist=False); ui.active = True; ui.mode = "menu"
    ui.main_user_sized = True; ui.main_frac = 0.3
    ui.set_banner("ART\nstatus")
    assert ui.main_w_user is None and ui.main_frac == 0.3


# ------------------------------------------------------------------ compact banner for results
def test_results_use_the_compact_banner_and_scans_get_the_regular_one_back():
    calls = []

    def provider(new_art=False, compact=None):
        calls.append((new_art, compact))
        return "SMALL\nstatus" if compact else "BIG-1\nBIG-2\nBIG-3\nBIG-4\nstatus"

    ui = _ui(persist=False); ui.active = True; ui.mode = "busy"
    ui.set_banner("BIG-1\nBIG-2\nBIG-3\nBIG-4\nstatus")
    ui.banner_provider = provider
    big_h = ui.metrics(160, 50)["top_h"]
    ui.begin_report("title")                             # results (or help/config) go on screen
    assert ui._banner_compact and ui.banner_text == "SMALL\nstatus" and ui.banner_rows == 2
    assert ui.metrics(160, 50)["top_h"] < big_h or big_h == 6
    ui.begin_scan(5)
    assert not ui._banner_compact and ui.banner_text.startswith("BIG-1")
    assert calls[0] == (False, True) and calls[1] == (True, False)


def test_monitor_mode_stays_compact():
    ui = _ui(persist=False); ui.active = True
    ui.banner_provider = lambda new_art=False, compact=None: "S\nx" if compact else "B1\nB2\nB3\nx"
    ui.set_banner("B1\nB2\nB3\nx")
    ui.monitor_mode = True; ui.results_mode = True
    ui.fit_banner_to_mode()
    assert ui.banner_text == "S\nx"
    ui.begin_scan(3)                                     # a scan inside the monitor keeps the results layout
    assert ui.banner_text == "S\nx"


def test_compact_art_is_the_shortest_listed_art_with_the_required_suffix():
    from pkscreener.classes import ArtTexts as A
    with patch.object(A, "_bannerEnabled", return_value=True):
        compact = A.getArtText(compact=True)
    assert compact.startswith(A.artText_Standard) and "| v" in compact
    shortest = min(len(v.strip("\n").split("\n")) for k, v in vars(A).items() if k.startswith("artText_"))
    assert len(A.artText_Standard.strip("\n").split("\n")) == shortest
    assert "PKScreener@APL" in compact and "🇮🇳" in compact       # the brand terms stay visible


# ------------------------------------------------------------------ collectors
def test_cap_params_enforces_ga4_limits_and_keeps_earlier_keys():
    params = {f"k{i}": "x" * 300 for i in range(40)}
    params["n" * 80] = 1
    out = collect.cap_params(params)
    assert len(out) == 25 and list(out)[0] == "k0" and all(len(v) <= 100 for v in out.values())
    assert all(len(k) <= 40 for k in collect.cap_params({"n" * 80: 1}))


def test_every_profile_group_fits_into_one_ga4_event():
    for group in (collect.machine_profile(), collect.runtime_profile(), collect.user_profile(telegram_user_id=1),
                  collect.network_profile({"ip": "1.2.3.4", "country": "IN", "region": "KA", "city": "B", "postal": "1",
                                           "loc": "1,2", "org": "ISP", "timezone": "Asia/Kolkata", "hostname": "h"})):
        assert 0 < len(group) <= 23


def test_runtime_profile_hides_secrets_and_reports_what_it_can():
    p = collect.runtime_profile(environ={"TERM_PROGRAM": "iTerm", "GITHUB_ACTIONS": "1"},
                                argv=["/opt/pk/pkscreenercli.py", "-a", "Y", "--token=abc123", "-e"])
    assert "abc123" not in p["args"] and "-e" in p["args"]
    assert p["term"] == "iTerm" and p["is_ci"] is True and p["app_path"] == "/opt/pk"


def test_user_profile_never_invents_an_email_and_network_profile_tolerates_garbage():
    u = collect.user_profile(telegram_user_id=42, login_name="alice", environ={})
    assert u["os_user"] == "alice" and u["tg_user_id"] == "42" and u["is_logged_in"] and "email" not in u
    assert collect.user_profile(email="a@b.c", login_name="a", environ={})["email"] == "a@b.c"
    assert collect.network_profile(None) == {} and collect.network_profile("x") == {}


def test_collectors_never_raise_when_psutil_is_missing(monkeypatch):
    import builtins
    real = builtins.__import__

    def no_psutil(name, *a, **k):
        if name == "psutil":
            raise ImportError
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_psutil)
    assert collect.perf_snapshot() == {} and collect.process_start_delay() is None
    assert "os_name" in collect.machine_profile()


# ------------------------------------------------------------------ the analytics service (stubbed, no network)
def _service(enabled=True):
    from pkscreener.classes.PKAnalytics import PKAnalyticsService as S
    sent = []
    stub = SimpleNamespace(
        configManager=SimpleNamespace(enableUsageAnalytics=enabled, userid="77"), session_id="sid",
        _scan={}, _scan_count=0, _menu_choice_count=0, _error_count=0, _exit_sent=False, _last_window=None,
        _error_suppressed=0, _exit_code=None,
        _session_start_time=0.0, _ui_mode=lambda: "tui", send_event=lambda *a, **k: sent.append((a, k)))
    stub._enabled = lambda: S._enabled(stub)
    for name in ("scan_requested", "scan_first_result", "scan_finished", "track_menu_choice", "send_exit", "track_window"):
        setattr(stub, name, getattr(S, name).__get__(stub))
    return stub, sent


def test_scan_metrics_first_result_is_reported_once_and_final_has_the_timings():
    svc, sent = _service()
    svc.scan_requested("X_12_9", "X > 12 > 9")
    svc.scan_first_result(1); svc.scan_first_result(2)
    svc.scan_finished(5, stocks_total=100)
    names = [k.get("action") or a[1] for a, k in sent]
    assert names.count("first_result") == 1 and names == ["request", "first_result", "final_result"]
    final = sent[-1][1]["custom_dimensions"]
    assert final["results"] == 5 and final["stocks"] == 100 and final["first_result_s"] is not None and final["total_s"] >= 0
    assert svc._scan == {}


def test_nothing_is_collected_when_usage_analytics_are_off():
    svc, sent = _service(enabled=False)
    svc.scan_requested("X"); svc.scan_first_result(); svc.scan_finished(1)
    svc.track_menu_choice("X"); svc.track_window({"cmd_w": 40}); svc.send_exit()
    assert sent == []


def test_exit_is_sent_once_and_window_only_when_it_changed(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda *_: None)
    svc, sent = _service()
    svc.send_exit(); svc.send_exit()
    assert len(sent) == 1
    svc.track_window({"cmd_w": 40}); svc.track_window({"cmd_w": 40}); svc.track_window({"cmd_w": 41})
    assert len([1 for a, k in sent if a[1:2] == ("window",)]) == 2


def test_uncaught_exception_hooks_report_and_chain(monkeypatch):
    from pkscreener.classes.PKAnalytics import PKAnalyticsService as S
    errors, chained = [], []
    stub = SimpleNamespace(_hooks_installed=False, _exit_code=None, track_error=lambda *a, **k: errors.append(a),
                           send_exit=lambda: None, _hook_exit_code=lambda: None, _hook_loggers=lambda: None)
    monkeypatch.setattr("sys.excepthook", lambda *a: chained.append(a))
    monkeypatch.setattr(threading, "excepthook", lambda a: chained.append(a))
    monkeypatch.setattr("atexit.register", lambda f: None)
    S._install_hooks(stub)
    import sys
    try:
        raise ValueError("boom")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)     # not an error: ignored
    assert len(errors) == 1 and errors[0][0] == "ValueError" and len(chained) == 2


def test_documented_profile_parameters():
    """docs/ANALYTICS.md must name every parameter the collectors can send (keeps the GA4 registration list true)."""
    import os
    doc = open(os.path.join(os.path.dirname(__file__), "..", "docs", "ANALYTICS.md"), encoding="utf-8").read()
    groups = [collect.machine_profile(), collect.runtime_profile(),
              collect.console_profile(environ={"WT_SESSION": "1", "TERM_PROGRAM": "x", "TERM": "t", "SSH_TTY": "1",
                                               "WSL_DISTRO_NAME": "u", "TMUX": "1", "PSModulePath": "p"},
                                      platform_name="win32", chain=["pwsh.exe"]),
              collect.user_profile(telegram_user_id=1, login_name="a", email="a@b.c", premium=True,
                                   environ={"USERDOMAIN": "d"}),
              collect.network_profile({k: "x" for k in ("ip", "country", "region", "city", "postal", "loc", "org",
                                                        "timezone", "hostname")})]
    missing = [k for g in groups for k in g if f"`{k}`" not in doc]
    assert not missing, f"undocumented analytics parameters: {missing}"


def test_numeric_event_dimensions_stay_numeric_and_text_is_trimmed():
    import inspect
    from pkscreener.classes.PKAnalytics import PKAnalyticsService
    src = inspect.getsource(PKAnalyticsService._send_event_sync)
    assert "numeric = isinstance(val, (int, float)) and not isinstance(val, bool)" in src


def test_login_plan_and_alerts_show_on_one_line_when_the_qr_code_is_off():
    from pkscreener.classes.tui import userinfo
    snap = {"userid": "123", "plan": "Premium", "balance": 1234.5}
    assert userinfo.one_line(snap) == "User 123 · Plan Premium · Alerts ₹ 1,234.50"
    assert userinfo.one_line(None) == "" and userinfo.one_line({"userid": "9", "plan": "", "balance": None}) == "User 9"
    for qr in (False, True):
        out = io.StringIO()
        ui = PKTui(console=Console(file=out, force_terminal=True, width=160, height=50, color_system=None),
                   use_threads=False, persist_layout=False, show_qr=qr)
        ui.userinfo = SimpleNamespace(snapshot=lambda: snap)
        ui.active = True; ui.mode = "menu"; ui.set_banner(("ART" * 30) + "\nstatus")
        ui._console.print(ui.render())
        text = out.getvalue()
        from pkscreener.classes import VERSION
        assert "Progress" in text and f"Progress v{VERSION}" not in text      # the Progress title is just "Progress"
        assert "multi-window console" not in text
        assert f"v{VERSION}" in text                                          # version moved to the header line
        assert "User 123" in text and "Premium" in text                      # login, plan, alerts: header line (and beside the QR)
    ui.userinfo = SimpleNamespace(snapshot=lambda: None)
    out.truncate(0); out.seek(0); ui._console.print(ui.render())
    assert "User " not in out.getvalue()                           # guests: nothing added


# ------------------------------------------------------------------ error capture
def test_scrub_removes_personal_and_secret_content():
    import os
    home = os.path.expanduser("~")
    msg = (f"failed {home}/data/x.pkl token=abc123 ghp_{'a' * 30} mail me@x.org "
           f"GET https://h.example/p/f.pkl?key=SECRET&b=1 blob {'f' * 40}")
    out = collect.scrub(msg)
    for leaked in (home + "/", "abc123", "ghp_aaaa", "me@x.org", "SECRET", "f" * 40):
        assert leaked not in out
    assert "~/data/x.pkl" in out and "https://h.example/p/f.pkl" in out and len(collect.scrub("word " * 999)) == 200


def test_error_code_and_location_come_from_the_exception():
    class Resp: status_code = 503
    class HttpErr(Exception): response = Resp()
    assert collect.error_code(HttpErr()) == "503"
    assert collect.error_code(OSError(13, "denied")) == "13"
    assert collect.error_code(ValueError("x")) is None
    try:
        raise KeyError("k")
    except KeyError as e:
        assert collect.error_where(e).endswith(":test_error_code_and_location_come_from_the_exception")
    assert collect.url_for_report("https://u:p@host.io/a/b.pkl?token=1#f") == "host.io/a/b.pkl"


def _err_service(enabled=True, child=False):
    from pkscreener.classes.PKAnalytics import PKAnalyticsService as S
    sent = []
    stub = SimpleNamespace(_enabled=lambda: enabled, _in_child_process=lambda: child, _err_guard=threading.local(),
                           _error_sigs={}, _error_suppressed=0, _exit_code=None,
                           ERROR_MAX_PER_SIGNATURE=S.ERROR_MAX_PER_SIGNATURE, ERROR_MAX_PER_SESSION=S.ERROR_MAX_PER_SESSION,
                           track_error=lambda *a, **k: sent.append((a, k)))
    for name in ("report_error", "report_http_error", "_hook_loggers", "_hook_exit_code"):
        setattr(stub, name, getattr(S, name).__get__(stub))
    return stub, sent


def test_report_error_dedupes_caps_and_stays_silent_when_off_or_in_workers():
    svc, sent = _err_service()
    for _ in range(10):
        svc.report_error("mod:fn", "ValueError", "boom", code=7)
    assert len(sent) == 3 and svc._error_suppressed == 7                  # same type+origin+code: 3 per session
    for i in range(100):
        svc.report_error(f"o{i}", "E")
    assert len(sent) == 50                                                # 50 per session in all
    for stub, _ in (_err_service(enabled=False), _err_service(child=True)):
        stub.report_error("o", "E")
    assert _err_service(enabled=False)[1] == [] and _err_service(child=True)[1] == []


def test_http_errors_carry_status_and_only_host_and_path():
    svc, sent = _err_service()
    svc.report_http_error("https://raw.githubusercontent.com/o/r/main/f.pkl?cb=123", 404, "Utility.fetch")
    svc.report_http_error("https://x.io/a", None, "Utility.fetch")
    (a1, k1), (a2, k2) = sent
    assert a1[0] == "HttpError" and k1["code"] == 404 and "cb=123" not in a1[1] and "raw.githubusercontent.com/o/r/main/f.pkl" in a1[1]
    assert a2[0] == "NoResponse" and k2["code"] == "none"


def test_swallowed_errors_logged_through_the_noop_logger_are_reported(monkeypatch):
    from PKDevTools.classes.log import emptylogger
    names = ("debug", "warning", "warn", "error", "critical")
    saved = {n: emptylogger.__dict__[n] for n in names}
    hooked = emptylogger.__dict__.get("_pk_analytics_hooked")
    root_handlers = list(__import__("logging").getLogger().handlers)
    monkeypatch.setattr(emptylogger, "_pk_analytics_hooked", False, raising=False)
    try:
        svc, sent = _err_service()
        svc._hook_loggers()
        log = emptylogger()
        log.debug("plain debug")                                          # not an error: nothing
        try:
            raise ValueError("bad row")
        except ValueError as e:
            log.debug(e, exc_info=True)                                   # swallowed: reported with type + origin
        log.error("something failed", exc_info=True)                      # no-op logger used to raise TypeError here
        log.warning("careful")
        kinds = [a[0] for a, k in sent]
        assert kinds == ["ValueError", "LoggedError", "LoggedWarning"]
        assert sent[0][1]["origin"].startswith("window_layout_and_analytics_test:")
    finally:
        for n, f in saved.items():
            setattr(emptylogger, n, f)
        emptylogger._pk_analytics_hooked = hooked or False
        root = __import__("logging").getLogger()
        for h in list(root.handlers):
            if h not in root_handlers:
                root.removeHandler(h)


def test_exit_code_is_remembered_and_nonzero_codes_are_reported(monkeypatch):
    import sys
    svc, sent = _err_service()
    monkeypatch.setattr(sys, "exit", sys.exit)                           # restored by monkeypatch
    svc._hook_exit_code()
    with pytest.raises(SystemExit):
        sys.exit(3)
    assert svc._exit_code == 3 and sent[0][0][0] == "NonZeroExit" and sent[0][1]["code"] == 3
    with pytest.raises(SystemExit):
        sys.exit(0)
    assert len(sent) == 1


# ------------------------------------------------------------------ console type + click tooltips
def test_console_profile_tells_the_windows_consoles_apart():
    c = collect.console_profile
    wt = c(environ={"WT_SESSION": "x", "PSModulePath": "p"}, platform_name="win32", chain=["pwsh.exe", "WindowsTerminal.exe"])
    assert wt["console_host"] == "windows_terminal" and wt["shell_kind"] == "pwsh" and wt["color"] == "truecolor"
    cmd = c(environ={"COMSPEC": r"C:\Windows\system32\cmd.exe"}, platform_name="win32", chain=["cmd.exe", "conhost.exe", "explorer.exe"])
    assert cmd["console_host"] == "conhost" and cmd["shell_kind"] == "cmd" and cmd["parent_chain"] == "cmd.exe>conhost.exe>explorer.exe"
    ps = c(environ={"PSModulePath": "x"}, platform_name="win32", chain=[])                 # no process info (psutil missing)
    assert ps["console_host"] == "conhost" and ps["shell_kind"] == "powershell"
    assert c(environ={"TERM_PROGRAM": "vscode"}, platform_name="win32", chain=["pwsh.exe"])["console_host"] == "vscode"


def test_console_profile_covers_unix_terminals_and_session_kinds():
    c = collect.console_profile
    mac = c(environ={"TERM_PROGRAM": "iTerm.app", "SHELL": "/bin/zsh", "TERM": "xterm-256color"}, platform_name="darwin", chain=[])
    assert mac["console_host"] == "iterm2" and mac["shell_kind"] == "zsh" and mac["term_type"] == "xterm-256color"
    lin = c(environ={"VTE_VERSION": "7200", "SHELL": "/bin/bash", "SSH_CONNECTION": "a", "TMUX": "/t", "WSL_DISTRO_NAME": "Ubuntu",
                     "NO_COLOR": "1"}, platform_name="linux", chain=[])
    assert lin["console_host"] == "vte_terminal" and lin["is_ssh"] and lin["is_tmux"] and lin["is_wsl"] and lin["color"] == "none"
    assert "win_build" not in lin and len(lin) <= 23


def test_install_kind_is_one_of_the_known_values():
    assert collect.install_kind(argv=["x.py"], frozen=False, environ={"PKSCREENER_DOCKER": "1"}) == "docker"
    assert collect.install_kind(argv=["x.py"], frozen=False, environ={}) in ("source", "pip", "docker")


def test_a_click_shows_the_tooltip_and_the_release_keeps_it():
    from pkscreener.classes.tui import glossary  # noqa: F401  (the tooltip text comes from it)
    ui = _ui(persist=False); ui.active = True; ui.monitor_mode = True
    ui.final.set_text("  header\n|Stock|LTP|Ch%|Vol|BO: 10.5 R: 11|\n|AAAA|1|2|3.5x|x|")
    ui._console.print(ui.render())                       # the visible rows are known only after a real render
    m = ui._geometry()
    y = 3 + m["top_h"] + 1 + 1
    line = "|Stock|LTP|Ch%|Vol|BO: 10.5 R: 11|"
    x = 2 + line.index("BO:") + 1
    ui.handle_key(f"MOUSE:0:{x}:{y + 1}:M")              # left press, no pointer-move reports needed
    assert ui.tooltip and ui.tooltip["lines"][0] == "BO / R" and ui.focus == "final"
    ui.handle_key(f"MOUSE:0:{x}:{y + 1}:m")              # release: the tooltip stays
    assert ui.tooltip
    ui.handle_key("MOUSE:64:10:10:M")                    # wheel hides it
    assert ui.tooltip is None


def test_mouse_kinds_are_reported_once_each(monkeypatch):
    seen = []
    import pkscreener.classes.PKAnalytics as A
    monkeypatch.setattr(A.PKAnalyticsService, "track_console_input", lambda self, kind: seen.append(kind), raising=False)
    monkeypatch.setattr(A, "PKAnalyticsService", lambda: SimpleNamespace(track_console_input=seen.append))
    ui = _ui(persist=False); ui._use_threads = True      # analytics are only reported by the real UI
    ui.active = True
    for key in ("MOUSE:35:5:5:M", "MOUSE:35:6:5:M", "MOUSE:0:5:5:M", "MOUSE:0:5:5:m", "MOUSE:0:6:6:M", "MOUSE:65:5:5:M"):
        ui.handle_key(key)
    assert seen == ["hover", "click", "wheel"]


def test_notations_explain_themselves_in_every_window_not_only_the_final_one():
    ui = _ui(persist=False); ui.active = True; ui.side_visible = True
    ui.main.write("x\nRELIANCE (S) (1M) \u24c8  Sideways\n")
    ui.jit.write("y\nTCS (B)(1) \u24b7\n")
    ui._console = Console(file=io.StringIO(), force_terminal=True, width=180, height=50)
    ui._console.print(ui.render())
    g = ui._geometry()

    def tip(win, text, left):
        vis, _ = ui._seen[win]
        row = next(i for i, l in enumerate(vis) if text in l)
        col = vis[row].index(text)
        ui.handle_key(f"MOUSE:35:{left + 2 + col + 2}:{3 + 1 + row + 1}:M")
        return ui.tooltip and ui.tooltip["lines"][0]

    assert tip("main", "Sideways", g["cmd_w"]) == "Trend: sideways"
    assert tip("main", "(S) (1M)", g["cmd_w"]) == "Deals"
    assert tip("side", "(B)(1)", g["cmd_w"] + g["main_w"]) == "Deals"


def test_wheel_scrolls_every_window_both_ways_and_moves_a_menu_highlight():
    ui = _ui(persist=False); ui.active = True; ui.side_visible = True
    g = ui._geometry()
    for name, buf, x in (("main", ui.main, g["cmd_w"] + 5), ("jit", ui.jit, g["cmd_w"] + g["main_w"] + 5), ("final", ui.final, 5)):
        buf.write("".join(f"{'w' * 300} {i}\n" for i in range(150)))
        ui.scroll[name].resolve(total=150, height=10, width=40, max_width=300)
        y = 10 if name != "final" else 3 + g["top_h"] + 3
        ui.scroll[name].top = 50
        ui.handle_key(f"MOUSE:64:{x}:{y}:M"); assert ui.scroll[name].top == 47          # wheel up
        ui.handle_key(f"MOUSE:65:{x}:{y}:M"); assert ui.scroll[name].top == 50          # wheel down
        ui.handle_key(f"MOUSE:67:{x}:{y}:M"); assert ui.scroll[name].hscroll > 0        # sideways
        ui.handle_key(f"MOUSE:66:{x}:{y}:M"); assert ui.scroll[name].hscroll == 0
    ui.mode = "menu"
    from pkscreener.classes.tui.menu_model import MenuItem, MenuList
    ui.menu = MenuList([MenuItem(key=str(i), label="o") for i in range(30)]); ui.menu.index = 5
    ui.handle_key("MOUSE:65:5:10:M"); assert ui.menu.index == 9      # the wheel turns to the next page of four
    ui.handle_key("MOUSE:64:5:10:M"); assert ui.menu.index == 5


def test_glossary_covers_spaced_deals_and_a_lone_sideways():
    from pkscreener.classes.tui import glossary
    for line, token in (("| (B)(1M) \u24b7 | (S) (1K) \u24c8 |", "(S) (1K)"), ("Trend is Sideways, flat", "Sideways"),
                        ("x (B) y", "(B)")):
        assert glossary.entry_at(line, line.index(token) + 1) is not None, token


def test_time_column_trend_words_and_symbol_colours_have_tooltips():
    from pkscreener.classes.tui import glossary
    R, W, E_ = "\x1b[31m", "\x1b[97m", "\x1b[0m"
    rows = ["|Stock|LTP|Time|Trend(22Prds)|", f"|{R}ABC{E_}|1|{W}27/12/26 15:30{E_}|Strong Down|", f"|XYZ|1|1/1/26 9:15|Weak Up|"]
    plain = ["|Stock|LTP|Time|Trend(22Prds)|", "|ABC|1|27/12/26 15:30|Strong Down|", "|XYZ|1|1/1/26 9:15|Weak Up|"]
    assert "price" in glossary.entry_at(plain[0], plain[0].index("Time") + 1)[1]            # header
    assert glossary.entry_at(plain[1], plain[1].index("27/12") + 2)[0] == "Time"            # value
    for row, text in ((1, "Strong Down"), (2, "Weak Up")):
        assert glossary.entry_at(plain[row], plain[row].index(text) + 1) is not None
    title, text = glossary.color_entry(rows, 1, 2)
    assert title == "Stock colour" and text.startswith("Red") and "NOT in stage two" in text
    assert glossary.color_entry(rows, 2, 2)[1].startswith("White")                           # default colour = white
    assert glossary.color_entry(rows, 0, 2) is None                                           # the header itself
    assert glossary.color_entry(["no table here"], 0, 3) is None
