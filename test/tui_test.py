"""Fast, network-free tests for the multi-window TUI building blocks."""
import io
import threading
import time
from datetime import datetime, timedelta

from rich.console import Console

from pkscreener.classes.tui import keys, process_control
from pkscreener.classes.tui.ansi_buffer import AnsiBuffer
from pkscreener.classes.tui.app import PKTui
from pkscreener.classes.tui.menu_model import MenuItem, MenuList, strip_ansi
from pkscreener.classes.tui.time_travel import slide_time_window, step_time


def test_ansi_buffer_cr_and_cursor_up_redraw():
    b = AnsiBuffer()
    b.write("a\nb\nc\n")
    b.write("\x1b[3A\x1b[2KX\nY\nZ\n")
    assert [l for l in b.snapshot() if l] == ["X", "Y", "Z"]
    b.write("spin1\rspin2\n")
    assert b.snapshot()[-2] == "spin2"


def test_ansi_buffer_keeps_colour_and_drops_other_codes():
    b = AnsiBuffer()
    b.write("\x1b[?25l\x1b[32mgreen\x1b[0m\n")
    assert b.snapshot()[0] == "\x1b[32mgreen\x1b[0m"


def test_ansi_buffer_trims_and_clears():
    b = AnsiBuffer(max_lines=5)
    b.write("".join(f"{i}\n" for i in range(20)))
    assert len(b) <= 6
    b.write("\x1b[2J")
    assert b.snapshot() == [""]


def test_key_decoding():
    assert keys.decode_sequence("\x1b[A") == "UP"
    assert keys.decode_sequence("\x1b[D") == "LEFT"
    assert keys.decode_sequence("\x1b[5~") == "PGUP"
    assert keys.decode_sequence("\r") == "ENTER"
    assert keys.decode_sequence("\x1b") == "ESC"
    assert keys.decode_sequence("x") == "CHAR:x"
    assert keys.decode_sequence("\xe0K") == "LEFT"
    assert keys.to_direction("ENTER") == "RETURN"
    assert keys.to_direction("CHAR:c") == "CANCEL"
    assert keys.to_direction("CHAR:z") is None


def test_menu_list_navigation_and_typing():
    m = MenuList([MenuItem("1", "a"), MenuItem("10", "b"), MenuItem("X", "c")], default="X")
    assert m.result() == "X"
    m.move(1)
    assert m.result() == "1"
    m.move(-1); m.move(-1)
    assert m.result() == "10"
    m.type_char("1")
    assert m.current.key == "1" and m.result() == "1"
    m.type_char("0")
    assert m.current.key == "10"
    m.buffer = ""; m.type_char("9")
    assert m.result() == "9"  # free-form answers still pass through
    assert MenuList.window(100, 50, 10) == (45, 55)
    assert strip_ansi("\x1b[31mhi\x1b[0m") == "hi"


def test_step_time_clamps():
    now = datetime(2026, 1, 10, 12, 0, 0)
    assert step_time(now, "LEFT", now, "m", 5) == now - timedelta(minutes=1)
    assert step_time(now, "DOWN", now, "m", 5) == now - timedelta(minutes=5)
    assert step_time(now, "DOWN", now, "d", 1) == now - timedelta(days=1)
    assert step_time(now, "UP", now, "m", 5) == now
    assert step_time(now - timedelta(days=400), "LEFT", now, "m", 5) == now - timedelta(days=364)


def test_slide_time_window_drives_ui():
    now = datetime(2026, 1, 10, 12, 0, 0)

    class FakeUI:
        def __init__(self):
            self.keys = iter(["LEFT", "LEFT", "RETURN"]); self.shown = []
        def begin(self): pass
        def update(self, cur, d): self.shown.append((cur, d))
        def read(self): return next(self.keys)
        def end(self): self.ended = True

    ui = FakeUI()
    direction, current = slide_time_window(ui, lambda: now, lambda: "m", lambda: 5)
    assert direction == "RETURN" and current == now - timedelta(minutes=2) and ui.ended


def _ui():
    return PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=160, height=50), use_threads=False, show_qr=True)


def _ask(ui, prompt):
    box = {}
    t = threading.Thread(target=lambda: box.update(v=ui.input(prompt)), daemon=True)
    t.start()
    for _ in range(100):
        if ui.mode != "busy":
            break
        time.sleep(0.01)
    return t, box


def test_input_answered_from_menu_with_arrows():
    ui = _ui(); ui.active = True
    ui.publish_menu("Pick", [MenuItem("A", "x"), MenuItem("B", "y"), MenuItem("C", "z")], default="A")
    t, box = _ask(ui, "  [+] Select: ")
    ui.handle_key("DOWN"); ui.handle_key("DOWN"); ui.handle_key("UP"); ui.handle_key("ENTER")
    t.join(2)
    assert box["v"] == "B" and ui.mode == "busy"


def test_input_text_prompt_and_press_enter_ignores_stale_menu():
    ui = _ui(); ui.active = True
    ui.publish_menu("stale", [MenuItem("A", "x")])
    t, box = _ask(ui, "Press <Enter> to continue...")
    assert ui.mode == "text"
    ui.handle_key("ENTER"); t.join(2)
    assert box["v"] == ""
    t, box = _ask(ui, "Enter value > ")
    for k in ("CHAR:4", "CHAR:2", "BACKSPACE", "CHAR:3", "ENTER"):
        ui.handle_key(k)
    t.join(2)
    assert box["v"] == "43"


def test_focus_scroll_both_axes_and_side_toggle():
    ui = _ui(); ui.active = True
    ui.final.write("".join(f"line{i}\n" for i in range(200)))
    ui.scroll["final"].resolve(total=200, height=20, width=80, max_width=300)
    ui.handle_key("F4"); assert ui.focus == "final"
    ui.handle_key("PGDN"); assert ui.scroll["final"].top > 0
    ui.handle_key("HOME"); assert ui.scroll["final"].top == 0   # final window is top anchored
    ui.handle_key("RIGHT"); assert ui.scroll["final"].hscroll == 8
    ui.handle_key("ESC"); assert ui.focus == "cmd"
    ui.handle_key("TAB"); assert ui.focus == "main"
    ui.handle_key("BACKTAB"); assert ui.focus == "cmd"
    assert ui.side_name() == "jit"            # no debug logging -> live results
    assert not ui.side_shown()                # the Debug/Live window starts hidden ...
    ui.handle_key("CTRL_L"); assert ui.side_shown() and not ui.show_logs   # ... Ctrl+L shows it first
    ui.handle_key("CTRL_L"); assert ui.show_logs is True
    ui._console.print(ui.render())            # renders without error


def test_busy_pause_stop_actions(monkeypatch):
    ui = _ui(); ui.active = True
    calls = []
    monkeypatch.setattr(process_control, "pause_children", lambda *a, **k: calls.append("pause"))
    monkeypatch.setattr(process_control, "resume_children", lambda *a, **k: calls.append("resume"))
    ui.on_stop = lambda: calls.append("stop")
    ui.handle_key("CHAR:p"); assert ui.paused
    ui.handle_key("CHAR:P"); assert not ui.paused
    ui.handle_key("CHAR:s")
    assert calls == ["pause", "resume", "stop"]


def test_time_travel_keys_are_not_swallowed_by_focus_handling():
    ui = _ui(); ui.active = True
    box = {}
    t = threading.Thread(target=lambda: box.update(k=ui.read_key()), daemon=True)
    t.start()
    time.sleep(0.05)
    ui.handle_key("TAB")  # would normally change focus; in keypress mode it is just a key
    t.join(2)
    assert box["k"] == "TAB" and ui.focus == "cmd"


def test_pause_resume_use_sigstop_sigcont():
    import signal
    sent = []
    assert process_control.pause_children(kill=lambda p, s: sent.append((p, s)), pids=[11, 12]) == 2
    process_control.resume_children(kill=lambda p, s: sent.append((p, s)), pids=[11])
    assert sent[0][1] == signal.SIGSTOP and sent[-1][1] == signal.SIGCONT


def test_should_use_tui_gating():
    from types import SimpleNamespace as NS
    from pkscreener.pkscreenercli import _should_use_tui
    assert _should_use_tui(NS(), environ={}) is True
    assert _should_use_tui(NS(classic=True), environ={}) is False
    assert _should_use_tui(NS(monitor="X"), environ={}) is True       # -m: the dashboard lives in the Final window
    assert _should_use_tui(NS(monitor="X", telegram=True), environ={}) is False
    assert _should_use_tui(NS(), environ={"RUNNER": "1"}) is False
    assert _should_use_tui(NS(prodbuild=True), environ={}) is False
    # --systemlaunched (what predefined piped scans pass) no longer forces the classic console
    assert _should_use_tui(NS(systemlaunched="X:12:9:2.5:>|X:0:31:", answerdefault="y", exit=True), environ={}) is True
    # a human running `-a Y -e -o X:12:9:2.5` still gets the multi-panel UI
    assert _should_use_tui(NS(answerdefault="Y", exit=True, options="X:12:9:2.5", log=True), environ={}) is True


# ---------------------------------------------------------------- v2 additions
def test_yes_no_and_listed_item_parsing():
    from pkscreener.classes.tui.menu_model import (is_confirm_prompt, parse_default,
                                                   parse_listed_items, parse_yes_no)
    m = parse_yes_no("\x1b[33m  [+] Do you want to continue? (Y/N): ")
    assert [i.key for i in m.items] == ["Y", "N"] and m.result() == "Y"
    assert parse_yes_no("Overwrite? [y/N]").result() == "N"
    assert parse_yes_no("Enter RSI") is None
    assert parse_default("Enter Min RSI value (Default=55): ") == "55"
    assert is_confirm_prompt("Press <Enter> to continue...")
    lines = ["noise", "", "  [+] Pick one", "     1 > First\t 2 > Second", "     10 > Tenth", "", "     X > Exit"]
    assert [i.key for i in parse_listed_items(lines)] == ["1", "2", "10", "X"]
    assert parse_listed_items(["| a > b | table |", "text"]) == []


def test_unpublished_menu_recovered_from_printed_output():
    ui = _ui(); ui.active = True
    ui.cmd.write("  [+] Choose\n     1 > Alpha\n     2 > Beta\n")
    t, box = _ask(ui, "  [+] Select: ")
    assert ui.mode == "menu"
    ui.handle_key("DOWN"); ui.handle_key("ENTER"); t.join(2)
    assert box["v"] == "2"
    t, box = _ask(ui, "Proceed? (Y/N) ")
    assert ui.mode == "menu"; ui.handle_key("RIGHT"); ui.handle_key("ENTER"); t.join(2)
    assert box["v"] == "N"


def test_press_any_key_confirm():
    ui = _ui(); ui.active = True
    t, box = _ask(ui, "Press any key to continue...")
    ui.handle_key("CHAR:z"); t.join(2)
    assert box["v"] == ""


def test_clear_screen_never_reroutes_results_being_printed(monkeypatch):
    from pkscreener.classes import tui, ConsoleUtility
    ui = _ui(); ui.active = True
    sent = []
    monkeypatch.setattr(ui, "emit", lambda kind, value="": sent.append((kind, value)))
    tui.set_ui(ui)
    try:
        ConsoleUtility.PKConsoleTools.clearScreen(forceTop=True)       # a menu cycle
        assert ("phase", "command") in sent and ("clear", "cmd") in sent
        sent.clear()
        ui.begin_final()                                                 # result tables follow
        sent.clear()
        ConsoleUtility.PKConsoleTools.clearScreen(forceTop=True)       # called mid-printing
        assert sent == [], "a clear while tables print must not switch the window"
        ui.in_final = False
    finally:
        tui.set_ui(None)


def test_router_sends_text_to_the_window_of_the_current_phase():
    from pkscreener.classes.tui.router import OutputRouter, marker  # noqa: F401
    bufs = {n: AnsiBuffer() for n in ("cmd", "main", "final", "jit", "logs")}
    r = OutputRouter(bufs)
    r.write("menu text\n" + marker("phase", "scan") + "progress\n")
    r.write(marker("ch", "main") + "banner\n" + marker("ch", "") + "still progress\n")
    r.write(marker("clear", "final") + marker("phase", "final") + "TABLE\n")
    half = marker("phase", "command")
    r.write(half[:7]); r.write(half[7:] + "prompt text\n")          # marker split across writes
    txt = {n: [l for l in b.snapshot() if l] for n, b in bufs.items()}
    assert txt["cmd"] == ["menu text", "prompt text"]
    assert txt["main"] == ["progress", "banner", "still progress"]
    assert txt["final"] == ["TABLE"]
    tok = "abc123"
    r.write(marker("sync", tok))
    assert r.wait_sync(tok, 0.1)


def test_live_results_window_gets_rows_one_by_one():
    ui = _ui(); ui.active = True
    ui.begin_scan(total=50)
    ui.jit_result({"Stock": "AAA", "LTP": 10.5, "%Chng": 1.2, "volume": 3.4, "RSI": 61}, 1)
    ui.jit_result({"Stock": "BBB", "LTP": 20.0, "%Chng": -0.4, "volume": 1.1}, 2)
    lines = [strip_ansi(l) for l in ui.jit.snapshot() if l]
    assert len(lines) == 3 and "AAA" in lines[1] and "BBB" in lines[2] and "RSI=61" in lines[1]
    assert ui.jit_count == 2 and ui.side_name() == "jit"


def test_scroll_state_clamps_and_describes():
    from pkscreener.classes.tui.scrolling import ScrollState
    st = ScrollState(follow_tail=False)
    assert st.resolve(total=100, height=10, width=50, max_width=120) == 0
    st.page(1); assert st.top == 9
    st.scroll_v(1000); assert st.top == 90
    st.scroll_h(1000); assert st.hscroll == 70
    assert "91-100/100" in st.describe()
    tail = ScrollState(follow_tail=True)
    assert tail.resolve(100, 10, 50, 50) == 90
    tail.scroll_v(-5); assert not tail.following
    tail.to_bottom(); assert tail.following


def test_scroll_view_never_cuts_or_obscures_rows_inside_its_window():
    from pkscreener.classes.tui.panels import ScrollView
    from pkscreener.classes.tui.scrolling import ScrollState
    buf = AnsiBuffer(); st = ScrollState(follow_tail=False)
    buf.write("".join(f"row{i:03d}|" + "x" * 150 + "|END\n" for i in range(30)))
    con = Console(file=io.StringIO(), force_terminal=False, width=60, height=10)
    con.print(ScrollView(buf, st), height=10)
    assert st.total == 30 and st.max_width >= 150 and st.height == 10
    out = con.file.getvalue().splitlines()
    assert out[0].startswith("row000") and len(out) <= 10
    st.scroll_h(1000)
    con2 = Console(file=io.StringIO(), force_terminal=False, width=60, height=10)
    con2.print(ScrollView(buf, st), height=10)
    assert "END" in con2.file.getvalue().splitlines()[0]   # the far right edge is reachable


def test_function_keys_decode():
    assert keys.decode_sequence("\x1bOP") == "F1"
    assert keys.decode_sequence("\x1b[14~") == "F4"


def test_renderer_never_draws_half_erased_table():
    """Scans print a table, erase it line by line and reprint it; frames must never show the gap."""
    class NullReader:
        def open(self): return True
        def close(self): pass
        def read_key(self, t=0.2): time.sleep(min(t, 0.05)); return None

    ui = PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=160, height=50),
               key_reader=NullReader(), use_threads=True)
    ui._orig_stdout = io.StringIO()
    frames = []
    ui._draw = lambda: frames.append([l for l in ui.results.snapshot(stable=True) if l.strip()])
    ui._running = True
    ui._spawn(ui._render_loop, "t")
    table = "".join(f"row{i}\n" for i in range(6))
    ui.results.write(table); ui.mark_dirty()
    end = time.time() + 1.0
    while time.time() < end:
        ui.results.write("\x1b[1A\x1b[2K" * 6); ui.mark_dirty()  # erase
        time.sleep(0.002)
        ui.results.write(table); ui.mark_dirty()                  # reprint
        time.sleep(0.004)
    ui._running = False
    time.sleep(0.2)
    assert frames, "renderer never drew"
    assert all(len(f) == 6 for f in frames), "a frame caught the table half erased"
    assert len(frames) < 60, "renderer is not throttled"


def test_fd_capture_catches_libraries_that_bind_the_original_stdout():
    """Halo-style code holds the original sys.stdout / writes to fd 1 and child processes: all must be captured."""
    import subprocess, sys, textwrap
    code = textwrap.dedent('''
        import os, sys, time
        from pkscreener.classes.tui.fdcapture import FdCapture
        got = {1: [], 2: []}
        early = sys.stdout                      # what Halo binds at import time
        cap = FdCapture(lambda t: got[1].append(t), lambda t: got[2].append(t))
        tty = cap.start(rows=30, cols=100)
        early.write("early-bound\\n"); early.flush()
        print("plain print", flush=True)
        os.system("echo from-child; echo err-child 1>&2")
        sys.stderr.write("to-stderr\\n"); sys.stderr.flush()
        size = os.get_terminal_size(1)
        isatty = sys.stdout.isatty()
        time.sleep(0.3)
        cap.stop()
        print("RESULT", "".join(got[1]).replace("\\r", "").split(), "".join(got[2]).split(), size.columns, isatty)
    ''')
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=20,
                         cwd=__import__("os").path.dirname(__import__("os").path.dirname(__file__)))
    line = [l for l in out.stdout.splitlines() if l.startswith("RESULT")][-1]
    assert "early-bound" in line and "plain" in line and "from-child" in line
    assert "to-stderr" in line and "err-child" in line
    assert line.rstrip().endswith("100 True")


def test_flags_and_variation_selectors_are_sanitised():
    b = AnsiBuffer()
    b.write("TM \U0001F1EE\U0001F1F3 ok\ufe0f\n")
    assert b.snapshot()[0] == "TM IN ok"


def test_hold_on_exit_waits_for_key_and_scrolls():
    ui = _ui(); ui.active = True; ui._running = True; ui._use_threads = True
    ui.final.write("banner\n" * 5 + "RESULT\n")
    t = threading.Thread(target=ui._hold_until_key, daemon=True); t.start()
    time.sleep(0.2)
    assert ui.mode == "hold" and t.is_alive()
    assert ui.focus == "final"
    ui.scroll["final"].resolve(total=6, height=3, width=40, max_width=40)
    ui.handle_key("DOWN"); assert ui.scroll["final"].top == 1
    ui.handle_key("ENTER"); t.join(2)
    assert not t.is_alive()


def test_hold_skipped_after_ctrl_c_or_recent_prompt():
    ui = _ui(); ui.active = True; ui._running = True; ui._use_threads = True
    ui.results.write("banner\n" * 5 + "RESULT\n")
    ui._interrupted = True
    ui._hold_until_key()  # returns immediately
    ui._interrupted = False; ui._last_input = time.monotonic()
    ui._hold_until_key()


def test_log_handler_is_one_compact_line_without_stack():
    import logging
    ui = _ui()
    from pkscreener.classes.tui.app import _LogHandler
    ui.logs_enabled = True
    h = _LogHandler(ui)
    try:
        raise ValueError("boom")
    except ValueError:
        import sys
        rec = logging.LogRecord("x", logging.DEBUG, __file__, 1, "multi\nline", None, sys.exc_info())
    h.emit(rec)
    lines = [l for l in ui.logs.snapshot() if l]
    assert len(lines) == 1 and "ValueError: boom" in lines[0] and "Traceback" not in lines[0]


def test_log_handler_is_silent_until_logging_is_on():
    import logging
    ui = _ui()
    from pkscreener.classes.tui.app import _LogHandler
    _LogHandler(ui).emit(logging.LogRecord("x", logging.DEBUG, __file__, 1, "hello", None, None))
    assert not [l for l in ui.logs.snapshot() if l]


def test_debug_window_request_switches_logging_on_once():
    ui = _ui()
    calls = []
    ui.on_logs_wanted = lambda: calls.append(1)
    ui.active = True
    ui._logs_if_wanted()                       # Live Results window (default): nothing is logged
    assert not ui.logs_enabled and not calls
    ui.set_side_visible(True)
    ui._logs_if_wanted()                       # Live Results shown: still nothing
    assert not calls
    ui.side_mode = "logs"                      # the user picks the Debug Logs window
    ui._logs_if_wanted()
    for _ in range(100):
        if ui.logs_enabled:
            break
        time.sleep(0.02)
    ui._logs_if_wanted()
    assert ui.logs_enabled and calls == [1]


def test_banner_rows_without_banner_are_small_in_results_mode():
    ui = PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=160, height=50), use_threads=False,
               persist_layout=False, show_banner=False)
    ui.results_mode = True
    assert ui.metrics(160, 50)["top_h"] == 6
    ui.show_banner = True
    assert ui.metrics(160, 50)["top_h"] == 12


def test_std_stream_handlers_refused_while_ui_active(monkeypatch):
    import logging, sys
    ui = _ui(); ui._orig_stdout, ui._orig_stderr = sys.stdout, sys.stderr
    orig = logging.Logger.addHandler
    try:
        ui._attach_logging()
        lg = logging.getLogger("tui-dup-test")
        before = len(lg.handlers)
        lg.addHandler(logging.StreamHandler(sys.stderr))
        assert len(lg.handlers) == before            # raw stderr handler refused
        lg.addHandler(logging.NullHandler())
        assert len(lg.handlers) == before + 1        # others still work
    finally:
        ui._detach_logging()
    assert logging.Logger.addHandler is orig


# ------------------------------------------------- resize, mouse, mac-friendly keys
def test_mouse_and_modified_arrow_decoding():
    assert keys.decode_sequence("\x1b[<0;12;5M") == "MOUSE:0:12:5:M"
    assert keys.decode_sequence("\x1b[<64;3;4M") == "MOUSE:64:3:4:M"
    assert keys.decode_sequence("\x1b[<0;12;5m") == "MOUSE:0:12:5:m"
    assert keys.decode_sequence("\x1b[1;2C") == "MRIGHT" and keys.decode_sequence("\x1b[1;5A") == "MUP"
    assert keys.decode_sequence("\x1bb") == "MLEFT"
    assert keys.decode_sequence("\x15") == "CTRL_U" and keys.decode_sequence("\x04") == "CTRL_D"


def test_command_window_is_narrow_while_scanning_and_wide_for_prompts():
    ui = _ui()
    ui.mode = "busy"; busy = ui.metrics(180, 48)["cmd_w"]
    ui.menu = MenuList([MenuItem(key="1", label="Scanners for every index, with all of the scan types")], title="Pick")
    ui.mode = "menu"; menu = ui.metrics(180, 48)["cmd_w"]
    assert busy < menu
    m = ui.metrics(180, 48)
    assert m["cmd_w"] + m["main_w"] + m["side_w"] == 180


def test_keyboard_resize_changes_the_boundaries():
    ui = _ui(); ui.active = True; ui.mode = "menu"
    before = dict(ui.metrics(160, 50))
    ui._geom = before
    ui.handle_key("MRIGHT")                        # cmd focused: widen the command window
    assert ui.metrics(160, 50)["cmd_w"] > before["cmd_w"]
    ui.handle_key("F4"); ui._geom = None; ui._geom = ui.metrics(160, 50)
    h = ui._geom["final_h"]
    ui.handle_key("MUP")                           # final focused: Up grows it
    assert ui.metrics(160, 50)["final_h"] > h
    ui.mode = "busy"                               # the Debug/Live window can be opened only while something runs
    ui.handle_key("F3"); ui._geom = ui.metrics(160, 50)
    side = ui._geom["side_w"]
    ui.handle_key("MRIGHT")                        # side focused: Right shrinks it
    assert ui.metrics(160, 50)["side_w"] < side


def test_mouse_click_focus_wheel_scroll_and_border_drag():
    ui = _ui(); ui.active = True; ui.mode = "menu"
    ui._geom = ui.metrics(160, 50)
    m = ui._geom
    ui.final.write("".join(f"r{i}\n" for i in range(100)))
    ui.scroll["final"].resolve(total=100, height=10, width=50, max_width=50)
    fy = 3 + m["top_h"] + 3
    ui.handle_key(f"MOUSE:0:10:{fy + 1}:M")        # left click inside the final window
    assert ui.focus == "final"
    ui.handle_key(f"MOUSE:65:10:{fy + 1}:M")       # wheel down
    assert ui.scroll["final"].top == 3
    ui.handle_key(f"MOUSE:64:10:{fy + 1}:M")       # wheel up
    assert ui.scroll["final"].top == 0
    ui.handle_key(f"MOUSE:0:{m['cmd_w'] + 1}:6:M")  # press on the cmd|main border
    ui.handle_key("MOUSE:32:61:6:M")               # drag
    ui.handle_key("MOUSE:0:61:6:m")                # release
    assert ui.cmd_w_user == 60 and ui._drag is None
    ui._geom = ui.metrics(160, 50)
    ui.handle_key(f"MOUSE:0:20:{3 + ui._geom['top_h'] + 1}:M")   # press on the top|final border
    ui.handle_key("MOUSE:32:20:20:M")
    assert ui.top_h_user == 16


def test_mac_friendly_scroll_keys_in_focused_window():
    ui = _ui(); ui.active = True
    ui.final.write("".join(f"r{i}\n" for i in range(100)))
    ui.handle_key("F4")
    ui.scroll["final"].resolve(total=100, height=10, width=50, max_width=300)
    ui.handle_key("CHAR:j"); assert ui.scroll["final"].top == 1
    ui.handle_key("CTRL_D"); assert ui.scroll["final"].top == 10
    ui.handle_key("CTRL_U"); assert ui.scroll["final"].top == 1
    ui.handle_key("CHAR:G"); assert ui.scroll["final"].top == 90
    ui.handle_key("CHAR:g"); assert ui.scroll["final"].top == 0
    ui.handle_key("CHAR:l"); assert ui.scroll["final"].hscroll == 8


def test_final_window_has_no_banner_and_results_collapse_the_top_windows(monkeypatch):
    ui = _ui(); ui.active = True; ui.mode = "menu"
    ui.set_banner(BANNER)
    assert ui.banner_rows == 4
    auto = ui.metrics(180, 48)["top_h"]
    sent = []
    monkeypatch.setattr(ui, "emit", lambda k, v="": sent.append((k, v)))
    written = []
    monkeypatch.setattr("sys.stdout", type("W", (), {"write": lambda self, t: written.append(t) or len(t),
                                                         "flush": lambda self: None})())
    ui.mode = "busy"                                       # the scan is over: no question is waiting
    ui.begin_final()
    assert sent == [("clear", "final"), ("phase", "command")] and written == []   # no banner in Final
    m = ui.metrics(180, 48)
    from pkscreener.classes.tui import upiqr
    assert m["top_h"] == upiqr.size()[1] + 2 <= auto and m["final_h"] > m["top_h"]   # results get the screen, QR kept
    ui.banner_rows = 20
    assert ui.metrics(180, 60)["top_h"] == 22                             # exactly the banner + its two borders
    ui.begin_scan(total=5)
    assert ui.metrics(180, 48)["top_h"] == auto                           # a new scan expands them again


def test_piped_step_defers_results_until_the_last_step(monkeypatch):
    ui = _ui(); ui.active = True; ui.mode = "menu"
    ui.set_banner(BANNER)
    sent = []
    monkeypatch.setattr(ui, "emit", lambda k, v="": sent.append((k, v)))
    ui.begin_scan(total=5)
    ui.begin_final(defer=True)                      # an intermediate step of a piped scan
    assert ("clear", "final") not in sent and ui.defer_results
    assert not ui.results_mode                      # windows are not collapsed yet
    ui.begin_scan(total=3)                          # the next step starts: live results restart
    ui.begin_final()                                # the last step
    assert ("clear", "final") in sent and not ui.defer_results and ui.results_mode


def test_results_channel_discards_deferred_output_and_shows_final_output(monkeypatch):
    from pkscreener.classes import tui as pktui
    ui = _ui(); ui.active = True
    monkeypatch.setattr(ui, "emit", lambda k, v="": ui.router.write(
        __import__("pkscreener.classes.tui.router", fromlist=["marker"]).marker(k, v)))
    monkeypatch.setattr(pktui, "get_ui", lambda: ui)
    ui.defer_results = True
    with pktui.results_channel():
        ui.router.write("intermediate table\n")
    assert "intermediate table" not in ui.final.snapshot_text() if hasattr(ui.final, "snapshot_text") else True
    ui.defer_results = False
    with pktui.results_channel():
        ui.router.write("last table\n")
    final = "\n".join(strip_ansi(str(l)) for l in ui.final.snapshot(stable=True))
    assert "last table" in final and "intermediate table" not in final


def test_help_lists_every_navigation_key_and_toggles():
    from pkscreener.classes.tui.help import help_lines
    text = "\n".join(help_lines())
    for needle in ("F1  F2  F3  F4", "Tab", "PgUp PgDn", "Fn+", "Mouse wheel", "Drag a border",
                   "Shift/Alt/Ctrl + arrows", "Ctrl+L", "F5", "j k  h l", "Pause", "Time travel"):
        assert needle in text, needle
    assert keys.decode_sequence("\x1b[15~") == "F5"
    ui = _ui(); ui.active = True
    ui.handle_key("F5"); assert ui.show_help
    ui._console.print(ui.render())
    ui.handle_key("CHAR:z"); assert ui.show_help          # modal
    ui.handle_key("ESC"); assert not ui.show_help
    ui.mode = "text"; ui.handle_key("CHAR:?"); assert not ui.show_help   # '?' is typed text in a prompt
    ui.mode = "busy"; ui.handle_key("CHAR:?"); assert ui.show_help


# ------------------------------------------------- pinned headers, banner fit, scan metrics
BANNER = "ART-1\nART-2 wide wide wide\nPython 3.11 | v1.2\nNIFTY 50 (1 | 2) | SENSEX (3 | 4)"
TABLE = ["P---K---S---C", "|Stock|LTP|%Chng|", "P===K===S===C"] + [f"|ROW{i:02d}|1|2|" for i in range(30)]


def test_pin_functions_find_banner_summary_and_table_header():
    from pkscreener.classes.tui.pinning import banner_end, final_pins, jit_pins, main_pins
    final = ["You chose: X > 12", *TABLE]
    full, compact = final_pins(final)
    assert full == [0, 1, 2, 3] and compact == [1, 2, 3]      # summary + header rows; no banner
    assert final_pins(["only text"]) == [[0]]
    main = ["", *BANNER.split("\n"), "progress 1", "progress 2"]
    assert banner_end(main, BANNER) == 5
    assert main_pins(main, BANNER) == [[0, 1, 2, 3, 4]]
    assert jit_pins(["hdr", "row"]) == [[0]]


def test_scroll_view_keeps_pinned_header_visible_while_scrolling():
    from pkscreener.classes.tui.panels import ScrollView
    from pkscreener.classes.tui.pinning import final_pins
    from pkscreener.classes.tui.scrolling import ScrollState
    buf = AnsiBuffer(); st = ScrollState(follow_tail=False)
    buf.write("You chose: X\n" + "\n".join(TABLE) + "\n")
    view = ScrollView(buf, st, final_pins)

    def paint():
        con = Console(file=io.StringIO(), force_terminal=False, width=60, height=14)
        con.print(view, height=14)
        return con.file.getvalue().splitlines()
    first = paint()
    st.scroll_v(10)
    later = paint()
    for out in (first, later):
        assert out[0].startswith("You chose")
        assert any(l.startswith("|Stock|LTP") for l in out[:10])    # table header never scrolls away
    assert "ROW00" in "\n".join(first) and "ROW00" not in "\n".join(later)
    assert "ROW10" in "\n".join(later)


def test_pins_fall_back_when_the_window_is_too_small():
    from pkscreener.classes.tui.panels import ScrollView
    from pkscreener.classes.tui.pinning import final_pins
    from pkscreener.classes.tui.scrolling import ScrollState
    buf = AnsiBuffer(); st = ScrollState(follow_tail=False)
    buf.write("You chose: X\n" + "\n".join(TABLE) + "\n")
    con = Console(file=io.StringIO(), force_terminal=False, width=60, height=7)
    con.print(ScrollView(buf, st, final_pins), height=7)
    out = con.file.getvalue().splitlines()
    assert out[0].startswith("P---K") and st.total > 8      # only the column header is pinned


def test_banner_window_fits_the_banner_and_a_user_resize_wins_over_every_later_banner():
    ui = _ui(); ui.active = True; ui.mode = "menu"; ui.side_visible = True
    ui.set_banner(BANNER)
    ui.cmd_w_user = 48                             # the width these assertions were written for (the default is now half)
    m = ui.metrics(180, 48)
    from pkscreener.classes.tui import upiqr
    qr = upiqr.size()[0] + 1                       # the UPI QR code always sits at the right of the window
    assert m["main_w"] == len("NIFTY 50 (1 | 2) | SENSEX (3 | 4)") + 4 + qr + ui._info_cols()   # + UPI/user/plan text beside the QR
    ui.main_w_user = None
    ui.set_banner("X" * 40 + "\nstatus")
    assert ui.metrics(180, 48)["main_w"] == 44 + qr + ui._info_cols()
    ui.handle_key("F2"); ui._geom = ui.metrics(180, 48)
    ui.handle_key("MRIGHT")                       # the user resizes: their size wins
    assert ui.main_w_user is None
    frac = ui.main_frac
    ui.set_banner(BANNER)                         # a new banner is rendered: the user's size is kept
    assert ui.main_w_user is None and ui.main_user_sized and ui.main_frac == frac


def test_scan_summary_reports_progress_and_metrics():
    ui = _ui(); ui.active = True
    ui.begin_scan(total=200)
    ui.jit_result({"Stock": "A"}, 1); ui.jit_result({"Stock": "B"}, 2)
    ui._scan_t0 -= 10
    text = ui.scan_summary()
    assert "2 found of 200 stocks (1.0%)" in text and "in 10." in text and "stocks/s" in text


def test_can_run_needs_a_tty_of_the_minimum_size():
    class T:
        def __init__(self, tty=True): self.tty = tty
        def isatty(self): return self.tty
        def fileno(self): return 1
    assert PKTui.can_run(T(), T(), size=(80, 24)) is True
    assert PKTui.can_run(T(), T(), size=(79, 24)) is False
    assert PKTui.can_run(T(), T(), size=(120, 23)) is False
    assert PKTui.can_run(T(False), T(), size=(200, 60)) is False


def test_layout_renders_at_the_minimum_terminal_size():
    ui = PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=80, height=24), use_threads=False)
    ui.active = True
    ui.set_banner("A" * 70 + "\nstatus")
    ui.final.write("row\n" * 30)
    ui._console.print(ui.render())
    m = ui.metrics(80, 24)
    assert m["cmd_w"] + m["main_w"] + m["side_w"] == 80 and m["top_h"] >= 6 and m["final_h"] >= 6


def test_login_progress_goes_to_the_progress_window_and_controls_say_login():
    from pkscreener.classes import tui
    ui = _ui(); ui.active = True
    sent = []
    ui.emit = lambda k, v="": (sent.append((k, v)), setattr(ui, "cur_phase", v) if k == "phase" else None)
    tui.set_ui(ui)
    try:
        assert [a[1] for a in ui.busy_actions()][:2] == ["Pause scan", "Stop scan  (same as Ctrl+C)"]
        with tui.progress("login"):
            assert ui.activity == "login"
            assert ui.busy_actions()[0][1].startswith("Stop login")      # no Pause for a login
            assert all(a[0] != "P" for a in ui.busy_actions())
            ui._run_action("P"); assert not ui.paused                   # and the key does nothing
        assert ui.activity == "scan"                       # restored afterwards
        assert sent == [("phase", "scan"), ("phase", "command")]   # progress -> main window, then back
    finally:
        tui.set_ui(None)


def test_validate_token_runs_inside_a_login_progress_block(monkeypatch):
    from pkscreener.classes import tui
    from pkscreener.classes.PKUserRegistration import PKUserRegistration
    seen = []
    monkeypatch.setattr(PKUserRegistration, "_validateToken", classmethod(lambda cls, retrialCount=0: seen.append(tui.is_active()) or (True, 0)))
    ui = _ui(); ui.active = True; tui.set_ui(ui)
    ui.emit = lambda k, v="": None
    try:
        assert PKUserRegistration.validateToken() == (True, 0)
        assert seen == [True] and ui.activity == "scan"
    finally:
        tui.set_ui(None)


# ---------------------------------------------------------------- piped scans run in-process
def test_piped_chain_options_are_extracted_from_the_launch_command():
    from pkscreener.classes import tui
    cmd = 'python3.12 pkscreener/pkscreenercli.py --systemlaunched -a y -e -o "X:12:9:2.5:>|X:0:31:>|X:0:27:" -l'
    assert tui.piped_chain_options(cmd) == "X:12:9:2.5:>|X:0:31:>|X:0:27:"
    assert tui.piped_chain_options("x.py -a y -o 'X:12:1:' --telegram") == "X:12:1:"
    assert tui.piped_chain_options("x.py -a y") is None and tui.piped_chain_options(None) is None


def test_queue_piped_scan_only_queues_with_the_ui_active(monkeypatch):
    from types import SimpleNamespace as NS
    from pkscreener.classes import tui
    args = NS()
    monkeypatch.setattr(tui, "is_active", lambda: False)
    assert tui.queue_piped_scan(args, "x.py -o 'X:12:1:>|X:0:27:'") is False and not hasattr(args, "pending_piped")
    monkeypatch.setattr(tui, "is_active", lambda: True)
    assert tui.queue_piped_scan(args, "x.py -o 'X:12:1:>|X:0:27:'") is True
    assert args.pending_piped == "X:12:1:>|X:0:27:"
    assert tui.queue_piped_scan(args, "x.py nothing") is False and tui.queue_piped_scan(None, "x -o 'X:1:'") is False


def test_cli_runs_a_queued_piped_scan_in_process_with_fresh_menus():
    from types import SimpleNamespace as NS
    from unittest.mock import MagicMock
    from pkscreener import globals as g
    from pkscreener.pkscreenercli import ApplicationRunner
    runner = ApplicationRunner.__new__(ApplicationRunner)
    runner.args = NS(pending_piped="X:12:9:2.5:>|X:0:31:>", options="P:1:1:12", maxdisplayresults=1)
    stale = {m: dict(getattr(g, m).menuDict) for m in ("m1", "m2", "m3", "m4")}
    g.m1.menuDict = {"stale-P-menu": object()}
    seen = {}
    def fake_main(userArgs):
        seen["options"], seen["menus"] = userArgs.options, len(g.m1.menuDict)
        return "r", "p"
    try:
        runner._run_queued_piped_scan(fake_main)
    finally:
        for m, d in stale.items():
            getattr(g, m).menuDict = d
    assert seen == {"options": "X:12:9:2.5:>|X:0:31:>", "menus": 0}        # menus reloaded for the X scan
    assert runner.pending_piped is None if hasattr(runner, "pending_piped") else runner.args.pending_piped is None
    assert (runner.results, runner.plain_results) == ("r", "p")
    runner.args.pending_piped = None
    runner._run_queued_piped_scan(MagicMock(side_effect=AssertionError("nothing queued")))   # no-op


def test_fd_capture_stop_never_hangs_while_a_child_still_holds_the_slave():
    import os
    import time
    from pkscreener.classes.tui.fdcapture import FdCapture
    cap = FdCapture(lambda t: None, lambda t: None)
    cap.start(24, 80)
    keep = os.dup(list(cap._slaves.values())[0])        # like a forked worker that outlives the UI
    t0 = time.time()
    cap.stop()
    os.close(keep)
    assert time.time() - t0 < 6


def test_piped_scan_summary_reports_the_full_universe_not_the_previous_stage(monkeypatch):
    ui = _ui(); ui.active = True; ui.mode = "menu"
    monkeypatch.setattr(ui, "emit", lambda k, v="": None)
    monkeypatch.setattr("sys.stdout", type("W", (), {"write": lambda self, t: len(t), "flush": lambda self: None})())
    ui.begin_scan(total=2200)                      # first scan of the chain: the whole universe
    ui.jit_count = 44
    ui.begin_final(defer=True)
    ui.begin_scan(total=44)                        # next steps only see the previous step's results
    ui.jit_count = 25
    ui.begin_final(defer=True)
    ui.begin_scan(total=25)
    ui.jit_count = 11
    text = ui.scan_summary()
    assert "11 found of 2200 stocks" in text and "3 piped scans" in text and "of 25" not in text
    ui.begin_final()
    ui.begin_scan(total=1900)                      # an ordinary scan afterwards starts afresh
    ui.jit_count = 3
    assert "3 found of 1900 stocks" in ui.scan_summary() and "piped" not in ui.scan_summary()


# ---------------------------------------------------------------- UPI QR code
def test_upi_qr_matrix_is_a_well_formed_version_3_code():
    from pkscreener.classes.tui import upiqr
    m = upiqr.matrix()
    assert len(m) == upiqr.MODULES == 29 and all(len(r) == 29 for r in m)
    finder = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
    for top, left in ((0, 0), (0, 22), (22, 0)):                      # the three position patterns
        assert ["".join("1" if m[top + y][left + x] else "0" for x in range(7)) for y in range(7)] == finder
    assert all(m[6][c] == (c % 2 == 0) for c in range(8, 21))         # timing patterns
    assert all(m[r][6] == (r % 2 == 0) for r in range(8, 21))
    assert m[21][8] is True                                           # the fixed dark module
    assert "PKScreener@APL" in upiqr.UPI_URI and upiqr.UPI_URI.startswith("upi://pay?")


def test_upi_qr_renders_dark_on_light_half_blocks_with_a_quiet_zone():
    from pkscreener.classes.tui import upiqr
    cols, rows = upiqr.size()
    lines = upiqr.render_rows()
    assert (cols, rows) == (33, 17) and len(lines) == rows and all(len(l.plain) == cols for l in lines)
    assert all(set(l.plain) == {"\u2580"} for l in lines)
    first = lines[0].spans[0].style
    assert "#ffffff" in str(first) and "#000000" not in str(first)   # the quiet zone is white


TALL_BANNER = "\n".join(f"ART-{i} wide wide wide" for i in range(13)) + "\nPython 3.11 | v1.2\nNIFTY 50 (1 | 2) | SENSEX (3 | 4)"


def test_qr_is_always_shown_and_the_banner_window_grows_to_hold_it():
    from pkscreener.classes.tui import upiqr
    ui = _ui(); ui.active = True; ui.mode = "menu"
    ui.set_banner(BANNER)                                # a 4-row banner: the code is taller, and still shown
    assert ui.qr_fits() and ui.main_w_user >= upiqr.size()[0]
    assert ui.metrics(180, 60)["top_h"] - 2 >= upiqr.size()[1]
    ui.begin_scan(total=1); ui.results_mode = True
    assert ui.metrics(180, 60)["top_h"] - 2 >= upiqr.size()[1]   # collapsed windows still hold all of it
    assert ui.metrics(180, 28)["top_h"] < upiqr.size()[1] + 2    # too small a terminal: results first


def test_banner_window_shows_the_qr_code_when_there_is_room_and_it_survives_scrolling():
    ui = _ui(); ui.active = True; ui.mode = "menu"
    ui.set_banner(BANNER)
    for i in range(40):
        ui.main.write(f"progress line {i}\n")
    out = io.StringIO()
    console = Console(file=out, force_terminal=True, width=200, height=60, color_system="truecolor")
    ui._console = console
    console.print(ui.render())
    assert out.getvalue().count("\u2580") >= 27 * 14 - 10            # all of the code is drawn
    ui.scroll["main"].offset = 20
    out2 = io.StringIO()
    ui._console = Console(file=out2, force_terminal=True, width=200, height=60, color_system="truecolor")
    ui._console.print(ui.render())
    assert out2.getvalue().count("\u2580") >= 27 * 14 - 10           # still there after scrolling
    small = io.StringIO()
    ui._console = Console(file=small, force_terminal=True, width=100, height=24, color_system="truecolor")
    ui._console.print(ui.render())                                    # too small: no QR, no crash
    assert small.getvalue().count("\u2580") < 27


# ------------------------------------------------------------------ Windows support (runs anywhere)
def test_can_run_windows_defaults_to_the_multi_window_ui(monkeypatch):
    from pkscreener.classes.tui import app as tui_app, winconsole
    tty = type("T", (), {"isatty": lambda s: True, "fileno": lambda s: 1})()
    monkeypatch.setattr(tui_app.winconsole, "is_windows", lambda: True)
    monkeypatch.delenv(winconsole.ENV_SWITCH, raising=False)
    assert tui_app.PKTui.can_run(tty, tty, size=(200, 50)) is True          # default on Windows now
    monkeypatch.setenv(winconsole.ENV_SWITCH, "0")
    assert tui_app.PKTui.can_run(tty, tty, size=(200, 50)) is False         # explicit opt-out: classic console
    monkeypatch.setenv(winconsole.ENV_SWITCH, "1")
    assert tui_app.PKTui.can_run(tty, tty, size=(200, 50)) is True
    assert tui_app.PKTui.can_run(tty, tty, size=(60, 10)) is False


def test_windows_opt_out_values():
    from pkscreener.classes.tui import winconsole
    assert winconsole.opted_out({winconsole.ENV_SWITCH: "0"}) and winconsole.opted_out({winconsole.ENV_SWITCH: "off"})
    assert not winconsole.opted_out({}) and not winconsole.opted_out({winconsole.ENV_SWITCH: "1"})


def test_windows_opt_in_values():
    from pkscreener.classes.tui import winconsole
    assert winconsole.opted_in({winconsole.ENV_SWITCH: "yes"}) and winconsole.opted_in({winconsole.ENV_SWITCH: "1"})
    assert not winconsole.opted_in({}) and not winconsole.opted_in({winconsole.ENV_SWITCH: "0"})


def _feed(text):
    it = iter(text)
    left = [len(text)]

    def getch():
        left[0] -= 1
        return next(it)
    return getch, lambda: left[0] > 0


def test_windows_key_sequences_decode():
    from pkscreener.classes.tui import keys
    cases = {"\x1b[A": "UP", "\x1b[6~": "PGDN", "\x1bOQ": "F2", "\x1b[1;2C": "MRIGHT", "a": "CHAR:a",
             "\xe0H": "UP", "\x00P": "DOWN", "\xe0I": "PGUP", "\x1b[<64;10;5M": "MOUSE:64:10:5:M"}
    for raw, want in cases.items():
        getch, kbhit = _feed(raw)
        assert keys.decode_sequence(keys.windows_sequence(getch, kbhit)) == want, raw


def test_windows_lone_escape_returns_esc():
    from pkscreener.classes.tui import keys
    assert keys.windows_sequence(lambda: "\x1b", lambda: False, wait=0.01) == "\x1b"


def test_pipe_mode_capture_orders_and_captures_child_output():
    import os
    import subprocess
    import sys
    from pkscreener.classes.tui.fdcapture import FdCapture
    out, err = [], []
    cap = FdCapture(out.append, err.append, mode="pipe")
    try:
        cap.start(24, 80)
        os.write(1, b"RAW1\n")
        os.write(2, b"RAW2\n")
        subprocess.run([sys.executable, "-c", "print('CHILD')"], check=False)
        deadline = time.time() + 3
        while time.time() < deadline and not ("CHILD" in "".join(out) and "RAW2" in "".join(err)):
            time.sleep(0.02)
    finally:
        cap.stop()
    assert "RAW1" in "".join(out) and "CHILD" in "".join(out) and "RAW2" in "".join(err)
    assert os.environ.get("COLUMNS") == "80"


def test_windows_pause_resume_use_injected_ntdll_calls(monkeypatch):
    from pkscreener.classes.tui import process_control as pc
    monkeypatch.setattr(pc.winconsole, "is_windows", lambda: True)
    monkeypatch.delattr(pc.signal, "SIGSTOP", raising=False)
    monkeypatch.delattr(pc.signal, "SIGCONT", raising=False)
    calls = []
    assert pc.pause_children(pids=[5, 6], win_suspend=lambda p: calls.append(("s", p)) or True) == 2
    assert pc.resume_children(pids=[5], win_resume=lambda p: calls.append(("r", p)) or True) == 1
    assert calls == [("s", 5), ("s", 6), ("r", 5)]


def test_windows_stop_sends_ctrl_c_event_not_sigint(monkeypatch):
    from pkscreener.classes.tui import process_control as pc
    monkeypatch.setattr(pc.winconsole, "is_windows", lambda: True)
    monkeypatch.setattr(pc, "resume_children", lambda *a, **k: 0)
    monkeypatch.setattr(pc.signal, "CTRL_C_EVENT", 0, raising=False)
    sent = []
    assert pc.stop_scan(kill=lambda pid, sig: sent.append((pid, sig))) is True
    assert sent == [(0, 0)]


def test_wincheck_capture_passes_here():
    # (the pause/resume check is wall-clock based and test suites stub time.sleep, so it is VM-only)
    from pkscreener.classes.tui import wincheck
    wincheck.RESULTS.clear()
    wincheck.check_capture(mode="pipe")
    bad = [r for r in wincheck.RESULTS if r[1] != "PASS"]
    assert not bad, bad


# ------------------------------------------------------------------ banner refresh
def test_replace_head_keeps_the_cursor_below_the_banner_consistent():
    from pkscreener.classes.tui.ansi_buffer import AnsiBuffer
    buf = AnsiBuffer()
    buf.write("A\nB\nstatus1\nprogress 1\nprogress 2")
    buf.replace_head(3, ["A", "B", "status2", "extra"])      # the banner grew by one line
    buf.write("\x1b[1A\x1b[2K\rrewritten")                 # progress bar repaint of 'progress 1'
    assert buf.snapshot() == ["A", "B", "status2", "extra", "rewritten", "progress 2"]


def test_refresh_banner_updates_in_place_and_keeps_user_sizes_when_the_footprint_is_unchanged():
    ui = _ui(); ui.active = True; ui.mode = "menu"
    old = "ART-1\nART-2\nNSE open | BSE open"
    ui.set_banner(old)
    ui.main.write(old + "\nprogress line\n")
    ui.main_w_user = 70                                    # user resized the window
    assert ui.refresh_banner("ART-1\nART-2\nNSE open | BSE clos")
    snap = [l.rstrip() for l in ui.main.snapshot()]
    assert snap[:4] == ["ART-1", "ART-2", "NSE open | BSE clos", "progress line"]
    assert ui.main_w_user == 70 and ui.banner_text.endswith("BSE clos")
    assert not ui.refresh_banner(ui.banner_text)           # nothing changed: nothing to do
    assert ui.refresh_banner("A much wider banner art line here\nART-2\nstatus")   # new art refits
    assert ui.main_w_user != 70


def test_banner_loop_calls_the_provider_periodically(monkeypatch):
    ui = _ui(); ui.active = True
    ui.set_banner("ART\nstatus 0")
    calls = []

    def provider(new_art):
        calls.append(new_art)
        ui._running = len(calls) < 4
        return f"ART\nstatus {len(calls)}"
    ui.banner_provider = provider
    ui.BANNER_REFRESH_SECS = 0.0
    ui._running = True
    monkeypatch.setattr("time.sleep", lambda s: None)
    ui._banner_loop()
    assert calls == [False] * 4 and ui.banner_text == "ART\nstatus 3"   # the 4th call came as it stopped


def test_ui_swaps_halo_for_noop_while_active_and_restores_it():
    """Halo binds the original stdout the panels replaced (WinError 1 on Windows): no spinner while the UI is up."""
    import PKDevTools.classes.PKHalo as pkHalo
    from pkscreener.classes.tui.app import _NoSpinner, PKTui
    ui = PKTui.__new__(PKTui)
    ui._saved = {}
    original = pkHalo.Halo
    ui._disable_spinners()
    try:
        assert pkHalo.Halo is _NoSpinner
        calls = []
        wrapped = pkHalo.PKHalo(text="")(lambda: calls.append(1) or "ok")
        assert wrapped() == "ok" and calls == [1]
        assert pkHalo.ENABLE_SPINNER is True  # OutputControls would hide "[+]" lines otherwise
    finally:
        ui._restore_spinners()
    assert pkHalo.Halo is original


def test_fd_stream_follows_dup2():
    """Streams bound to a descriptor keep working after dup2 re-points it (Windows WinError 1 regression)."""
    import os
    from pkscreener.classes.tui.app import _fd_stream
    r1, w1 = os.pipe()
    r2, w2 = os.pipe()
    fd = os.dup(w1)
    stream = _fd_stream(fd)
    stream.write("a\n")
    os.dup2(w2, fd)
    stream.write("b\n")
    stream.flush()
    assert os.read(r1, 10) == b"a\n"
    assert os.read(r2, 10) == b"b\n"
    for x in (r1, w1, r2, w2, fd):
        os.close(x)


def test_predefined_progress_status_restores_the_p_code():
    from pkscreener.classes.tui import predefined_progress_status as f
    assert f("X:12:9:2.5:>|X:0:31:>|X:0:23:>|X:0:27:").startswith("  [+] P_1_1_12 ")
    assert "P_1_4_1" in f("X:1:9:2.5:>|X:0:27:")
    assert f("X:12:1") is None


def test_scan_code_description_is_memoised():
    from pkscreener.classes.tui import scandesc
    assert scandesc.describe("P_1_1_12") is scandesc.describe("P_1_1_12")


def test_qr_is_hidden_unless_the_config_flag_is_on():
    from pkscreener.classes.tui.app import PKTui
    off = PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=160, height=50), use_threads=False)
    on = PKTui(console=Console(file=io.StringIO(), force_terminal=True, width=160, height=50), use_threads=False, show_qr=True)
    assert off.qr_fits() is False and on.qr_fits() is True
