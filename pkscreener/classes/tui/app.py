"""
PKScreener multi-window terminal UI.

::

    ┌ Command ───────┐┌ Banner & Progress ──┐┌ Debug Logs  /  Live Results ┐
    │ instructions + ││ console banner,      ││ logs when logging is on,     │
    │ arrow-key menu ││ data-load + scan     ││ otherwise every stock as it  │
    │ / input field  ││ progress             ││ is found (JIT)               │
    └────────────────┘└──────────────────────┘└──────────────────────────────┘
    ┌ Final Results (full width) ──────────────────────────────────────────────┐
    │ the result tables of a finished scan, top-anchored, nothing cut off      │
    └──────────────────────────────────────────────────────────────────────────┘

Every window scrolls vertically and horizontally.  The application itself is unchanged:
``input()`` is intercepted (answered in the Command window) and everything written to
stdout/stderr - including output of libraries and child processes - is captured at the
file-descriptor level and routed to a window by :class:`OutputRouter` according to the phase
the app is in (command / scan / final) and explicit channel markers (e.g. the banner).
"""
import atexit
import builtins
import logging
import os
import queue
import shutil
import sys
import threading
import time
import uuid

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.text import Text

from pkscreener.classes.tui import keys as tui_keys
from pkscreener.classes.tui import process_control
from pkscreener.classes.tui.ansi_buffer import AnsiBuffer, PanelStream
from pkscreener.classes.tui.fdcapture import FdCapture
from pkscreener.classes.tui.help import render_help
from pkscreener.classes.tui.live import format_jit_row, jit_header
from pkscreener.classes.tui.menu_model import (MenuList, is_confirm_prompt, parse_default,
                                               parse_listed_items, parse_yes_no, strip_ansi)
from rich.markup import escape
from pkscreener.classes.tui import layout_prefs
from pkscreener.classes.tui import panels
from pkscreener.classes.tui import upiqr
from pkscreener.classes.tui import chart_view, charts, tick_feed
from pkscreener.classes.tui import userinfo
from pkscreener.classes.tui import winconsole
from pkscreener.classes.tui import walkthrough
from pkscreener.classes.tui.panels import CommandView, Overlay, ScrollView, WithSideImage, wrap_tooltip
from pkscreener.classes.tui import glossary, scandesc, theme
from pkscreener.classes.tui.pinning import final_pins, jit_pins, main_pins
from pkscreener.classes.tui.router import OutputRouter, marker
from pkscreener.classes.tui.scrolling import ScrollState

MIN_COLS, MIN_ROWS = 80, 24
walkthrough_style = "bold white on blue"      # first-run tips: distinct from the yellow hover tooltips
WINDOWS = ("cmd", "main", "side", "final")   # focus order; "side" = logs or live results



class _NoSpinner:
    """Stand-in for ``halo.Halo`` while the multi-window UI owns the terminal."""

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def start(self, *args, **kwargs):
        return self

    def stop(self, *args, **kwargs):
        return self


class _TextState:
    def __init__(self, prompt, default=None, confirm=False):
        self.prompt = prompt
        self.default = default
        self.confirm = confirm  # "Press Enter / any key to continue"
        self.buffer = ""


class _LogHandler(logging.Handler):
    _COLORS = {"DEBUG": "\x1b[90m", "INFO": "\x1b[32m", "WARNING": "\x1b[33m",
               "ERROR": "\x1b[31m", "CRITICAL": "\x1b[1;31m"}

    def __init__(self, ui):
        super().__init__(level=logging.DEBUG)
        self.ui = ui

    def emit(self, record):
        if not getattr(self.ui, "logs_enabled", False):
            return      # logging is off until the user asks for the Debug window (or -l)
        try:
            msg = " ⏎ ".join(str(record.getMessage()).splitlines()) or ""
            if record.exc_info and record.exc_info[1] is not None:
                et = record.exc_info[0].__name__ if record.exc_info[0] else "Error"
                msg += f"  ⟶ {et}: {record.exc_info[1]}"  # full stack stays in the log file
            when = time.strftime("%H:%M:%S", time.localtime(record.created))
            color = self._COLORS.get(record.levelname, "")
            self.ui.logs.write(f"{color}{when} {record.levelname:<7} {record.module}: {msg}\x1b[0m\n")
            self.ui.mark_dirty()
        except Exception:
            pass


def _fd_stream(fd):
    """Text stream writing through CRT descriptor ``fd`` (looked up on every write, never a cached handle)."""
    import io
    return io.TextIOWrapper(io.FileIO(fd, "w", closefd=False), encoding="utf-8", errors="replace",
                            line_buffering=True)


class PKTui:
    def __init__(self, logs_enabled=False, console=None, key_reader=None, use_threads=True, background="black", show_qr=False,
                 persist_layout=None, layout_path=None, show_banner=True):
        self.logs_enabled = logs_enabled
        self.show_banner = bool(show_banner)   # config flag showBanner (the app passes it; off by default)
        self.on_logs_wanted = None             # callable(): turn real logging on when the Debug window is asked for
        self._logs_requested = False
        # window sizes the user chose are remembered across launches (the real UI only: tests stay off the disk)
        self.persist_layout = bool(use_threads) if persist_layout is None else bool(persist_layout)
        self._layout_path = layout_path
        self.show_qr = bool(show_qr)    # config flag showQrCode; off by default
        # one buffer per window; "results" is the historical name of the final-results window
        self.cmd = AnsiBuffer(max_lines=2000)
        self.main = AnsiBuffer(max_lines=5000)
        self.final = AnsiBuffer(max_lines=20000)
        self.jit = AnsiBuffer(max_lines=20000)
        self.logs = AnsiBuffer(max_lines=10000)
        self.results = self.final
        self.null = AnsiBuffer(max_lines=50)   # sink for output that must not be displayed
        self.router = OutputRouter({"cmd": self.cmd, "main": self.main, "final": self.final,
                                    "jit": self.jit, "logs": self.logs, "null": self.null},
                                   on_write=self.mark_dirty, on_clear=self._on_cleared)
        self.scroll = {"cmd": ScrollState(), "main": ScrollState(), "jit": ScrollState(),
                       "logs": ScrollState(), "final": ScrollState(follow_tail=False)}
        self.side_mode = "logs" if logs_enabled else "jit"   # what the third top window shows
        self.jit_count = 0
        self.jit_total = 0
        self.in_final = False   # program-order flag: result tables are being printed
        self.show_help = False
        self.keep_final = False     # analysis run: result tables accumulate in the Final window
        self.defer_results = False  # piped scan step that is not the last: its tables are not shown
        self.activity = "scan"      # what the busy controls act on: scan | login | ...
        self.cur_phase = "command"  # routing phase in program order (restored after progress blocks)
        self.results_mode = False   # results on screen: the top windows collapse to the banner height
        self.banner_rows = 0
        self.monitor_mode = False       # market monitor (-m): the dashboard owns the Final window, no Live Results window
        self.monitor_live_hook = None
        self.monitor_prompt_hook = None      # -m: answers a scan's question with its default
        self.monitor_stages_hook = None      # -m: how many scans the running option chains
        self.background = background
        self.bg_rgb = theme.parse_background(background)
        self.tooltip = None             # {"key", "lines", "x", "y"} while the pointer rests on a scan code
        self._walk_overlay = None       # the walkthrough tip as last drawn (click / Esc hit-testing)
        self._final_visible, self._final_hscroll = [], 0
        self.final_sel = None           # the highlighted Final Results row: its index in the final buffer
        self.chart = None               # ChartPane while a symbol's chart is on screen (it takes the Progress place)
        self.tick_feed = tick_feed.TickFeed()
        self._tick_stop = None          # threading.Event of the running tick poller (only while a chart is open)
        self.blink_until = 0.0
        self._blinker_alive = False
        self.dashboard_text = ""        # the monitor dashboard as last drawn; restored if the window is ever emptied   # callable(rows): repaint the dashboard while a scan runs
        self._live_rows, self._live_at = [], 0.0
        self.userinfo = userinfo.UserInfo(on_change=self.mark_dirty)   # login/plan/alerts balance beside the QR
        self.main_w_user = None  # width the current banner needs (user resizing clears it)
        self._scan_t0 = None
        # A piped scan runs several scans, each on the previous one's (smaller) result. Its summary
        # reports the stock universe the first scan started from and the time of the whole chain.
        self._in_pipe, self._pipe_total, self._pipe_t0, self._pipe_stages = False, None, None, 0
        self.banner_text = ""   # copied to the top of the Final Results window
        self.banner_provider = None   # callable(new_art) -> banner text; set by the app that renders banners
        # user-adjustable layout (None = automatic). The top windows have one height while a scan runs / a menu
        # is shown and another while results are on screen, so a size chosen for one never disturbs the other.
        self._top_h = {"scan": None, "results": None}
        self.cmd_w_user = None
        self._cmd_manual = False        # the user dragged/grew a window since the screen last changed
        self.menu_hits = {"options": [], "page_row": -1}   # where the current menu page is drawn (mouse clicks)
        self._sized_mode = None         # the mode the window sizes were last worked out for
        self.walk = walkthrough.Walkthrough(persist=self.persist_layout)   # first-run tips (see walkthrough.py)
        self._prompt_kind = None
        self.walk.results_provider = lambda: self.final.snapshot()
        self.main_frac = 0.5
        self.main_user_sized = False     # the user chose the Banner|Live split: a new banner must not undo it
        self._banner_compact = False
        self._input_seen = set()
        self.side_visible = False   # Debug/Live window: hidden at every launch; opened by the user while a scan runs
        self._seen = {}                  # window -> (visible raw lines, hscroll): what is on screen (tooltips)
        if self.persist_layout:
            self._load_layout()
        self._drag = None
        self._geom = None
        self.lock = threading.RLock()
        self.active = False
        self.mode = "busy"          # busy | menu | text | keypress | hold
        self.menu = None
        self.text = None
        self.key_panel = []
        self.pending_menu = None
        self.paused = False
        self.busy_index = 0
        self.focus = "cmd"          # cmd | main | side | final
        self.status = ""
        self._answers = queue.Queue()
        self._keys = queue.Queue()
        self._dirty = threading.Event()
        self._last_write = 0.0
        self._running = False
        self._threads = []
        self._console = console
        self._key_reader = key_reader
        self._use_threads = use_threads
        self._live = None
        self._saved = {}
        self._log_handler = None
        self._swapped_handlers = []
        self._suspended = False
        self._fdcap = None
        self._out = None            # real-terminal text file used for drawing
        self._interrupted = False
        self._last_input = 0.0
        self._hold_event = threading.Event()
        self.hold_on_exit = True
        self._stop_lock = threading.Lock()
        self.on_stop = process_control.stop_scan

    # ------------------------------------------------------------ properties
    @property
    def top_h_user(self):
        """Height the user gave the top windows for the current phase (None = automatic)."""
        return self._top_h["results" if self.results_mode else "scan"]

    @top_h_user.setter
    def top_h_user(self, value):
        """The user resized: that height holds for scans, menus and results alike for the rest of the session
        (the windows never jump again when results arrive)."""
        self._top_h["results"] = self._top_h["scan"] = value

    def side_shown(self):
        """The Debug Logs / Live Results window is on screen (never in the monitor, whose Final window shows both)."""
        return bool(self.side_visible and not self.monitor_mode and self.chart is None)

    def can_show_side(self):
        """The Debug/Live window can be opened only while the app is busy (a scan or load is running, or its
        results are being printed); at a prompt there is nothing to watch, so it stays hidden."""
        return self.mode == "busy"

    def set_side_visible(self, visible):
        """Show/hide the Debug/Live window. Opening it is refused at a prompt; the choice is per session
        and is never remembered (the window starts hidden at every launch)."""
        visible = bool(visible) and self.can_show_side()
        if visible == self.side_visible:
            return
        self.side_visible = visible
        if self.side_visible:
            self.walk.side_opened()
        if not self.side_visible and self.focus == "side":
            self.focus = "cmd"
        self._geom = None
        self.mark_dirty()

    def _load_layout(self):
        saved = layout_prefs.load(self._layout_path)
        self.cmd_w_user = saved.get("cmd_w")
        if "main_frac" in saved:
            self.main_frac, self.main_user_sized = saved["main_frac"], True
        self._top_h = {"scan": saved.get("top_h_scan"), "results": saved.get("top_h_results")}

    def layout_snapshot(self):
        return {"cmd_w": self.cmd_w_user, "main_frac": self.main_frac if self.main_user_sized else None,
                "top_h_scan": self._top_h["scan"], "top_h_results": self._top_h["results"]}

    def save_layout(self):
        """Remember the user's window sizes for the next launch (after a resize; silent, never raises)."""
        if not self.persist_layout:
            return
        layout_prefs.save(self.layout_snapshot(), self._layout_path)
        try:        # usage analytics (silent; no-op when switched off)
            from pkscreener.classes.PKAnalytics import PKAnalyticsService
            PKAnalyticsService().track_window(self.layout_snapshot())
        except Exception:
            pass

    @property
    def show_logs(self):
        return self.side_mode == "logs"

    def side_name(self):
        return "logs" if self.side_mode == "logs" else "jit"

    def _scroll_for(self, window):
        return self.scroll[self.side_name() if window == "side" else window]

    def set_dashboard(self, text, span=None, blink=0):
        """The monitor dashboard replaces the Final window's content atomically (not through the output
        stream, where clears, cursor moves and channel switches of the running scan could wipe it).
        ``span`` {top, bottom, left, right}: the widget rendered last - scrolled into view. ``blink``:
        seconds the rows marked blinking keep blinking (0: none)."""
        self.dashboard_text = text or ""
        self.final.set_text(self.dashboard_text)
        if span:
            self._scroll_into_view(span)
        if blink and blink > 0:
            self.blink_until = time.monotonic() + float(blink)
            if self._use_threads and not self._blinker_alive:
                self._blinker_alive = True
                self._spawn(self._blink_loop, "pk-tui-blink")
        self.mark_dirty()

    def blink_state(self):
        """None: nothing blinks any more; else True/False for the current half-second."""
        if time.monotonic() >= self.blink_until:
            return None
        return int(time.monotonic() * 2) % 2 == 0

    def _blink_loop(self):
        try:
            while self._running and self.blink_state() is not None:
                time.sleep(0.5)
                self.mark_dirty()
        finally:
            self._blinker_alive = False
            self.mark_dirty()

    def _scroll_into_view(self, span):
        """Scroll the Final window (both ways) so the latest widget is on screen; if it is bigger than the
        window, its top-left corner is."""
        st = self.scroll["final"]
        height, width = st.height or 0, st.width or 0
        if height:
            top, bottom = span["top"], span["bottom"]
            if top < st.top or bottom - top + 1 > height:
                st.top = top
            elif bottom >= st.top + height:
                st.top = bottom - height + 1
            st.following = False
        if width:
            left, right = span["left"], span["right"]
            if left < st.hscroll or right - left + 1 > width:
                st.hscroll = left
            elif right >= st.hscroll + width:
                st.hscroll = right - width + 1

    def bell(self):
        """Ring the terminal bell (on the real terminal, not into a window)."""
        out = self._out or getattr(self, "_orig_stdout", None)
        if out is None:
            return False
        try:
            out.write("\a")
            out.flush()
            return True
        except Exception:
            return False

    def _on_cleared(self, name):
        self.scroll[name].reset()

    # ------------------------------------------------------------- lifecycle
    @staticmethod
    def can_run(stdin=None, stdout=None, size=None):
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        if winconsole.is_windows() and winconsole.opted_out():
            return False  # Windows runs the multi-window UI by default; PKSCREENER_WINDOWS_TUI=0 / --classic opts out
        try:
            if not (stdin.isatty() and stdout.isatty()):
                return False
            cols, rows = size or os.get_terminal_size(stdout.fileno())
            return cols >= MIN_COLS and rows >= MIN_ROWS
        except Exception:
            return False

    def start(self):
        if self.active:
            return True
        self._orig_stdout, self._orig_stderr = sys.stdout, sys.stderr
        self._out = self._orig_stdout
        if self._key_reader is None:
            self._key_reader = tui_keys.KeyReader()
        if self._use_threads and not self._key_reader.open():
            return False
        if self._console is None:
            self._capture_output()
            self._console = Console(file=self._out, force_terminal=True)
        self._live = Live(self.render(), console=self._console, screen=True,
                          auto_refresh=False, redirect_stdout=False, redirect_stderr=False)
        self._live.start()
        self._mouse_reporting(True)
        self._install()
        self._hook_sigint()
        self.active = True
        self._running = True
        if self._use_threads:
            self._spawn(self._render_loop, "pk-tui-render")
            self._spawn(self._key_loop, "pk-tui-keys")
            self._spawn(self._banner_loop, "pk-tui-banner")
        atexit.register(self.stop)
        self.mark_dirty()
        return True

    def _mouse_reporting(self, on):
        """Ask the terminal for SGR mouse events (wheel, click, drag); Shift+drag still selects text."""
        if not self._use_threads:
            return
        try:
            out = self._out or self._orig_stdout
            out.write("\x1b[?1000h\x1b[?1003h\x1b[?1006h" if on else "\x1b[?1006l\x1b[?1003l\x1b[?1000l")
            out.flush()
        except Exception:
            pass

    def _capture_output(self):
        """Route fd 1/2 (and so every library / child process) into the windows."""
        if not self._use_threads:
            return
        try:
            size = shutil.get_terminal_size()
            self._fdcap = FdCapture(self.router.write, lambda t: self._fd_write(self.logs, t))
            self._out = self._fdcap.start(max(5, size.lines - 12), max(20, size.columns - 4))
            if self._fdcap.mode == "pipe" and winconsole.is_windows():
                self._rebind_std_streams()
        except Exception:
            self._fdcap = None
            self._out = self._orig_stdout

    def _rebind_std_streams(self):
        """Windows: dup2 onto fd 1/2 closes the console handle that CPython's console stream cached, so the
        original sys.stdout/stderr then fail with "[WinError 1] Incorrect function" (the handle value is
        reused by a pipe) - also after restore(). Streams bound to the *descriptor* follow every dup2."""
        self._orig_stdout = _fd_stream(1)
        self._orig_stderr = _fd_stream(2)
        sys.__stdout__, sys.__stderr__ = self._orig_stdout, self._orig_stderr
        if sys.stdout is not self._orig_stdout and not isinstance(sys.stdout, PanelStream):
            sys.stdout = self._orig_stdout
        if sys.stderr is not self._orig_stderr and not isinstance(sys.stderr, PanelStream):
            sys.stderr = self._orig_stderr

    def _fd_write(self, buf, text):
        buf.write(text)
        self.mark_dirty()

    def _hook_sigint(self):
        """Remember that the user pressed Ctrl+C so exit does not wait for a key."""
        try:
            import signal
            prev = signal.getsignal(signal.SIGINT)

            def handler(signum, frame):
                self._interrupted = True
                if callable(prev):
                    return prev(signum, frame)
                raise KeyboardInterrupt
            signal.signal(signal.SIGINT, handler)
        except Exception:  # not in the main thread / unsupported platform
            pass

    def _spawn(self, target, name):
        t = threading.Thread(target=target, name=name, daemon=True)
        t.start()
        self._threads.append(t)

    def stop(self, dump_tail=True):
        with self._stop_lock:
            if not self.active:
                return
            if self.paused:
                process_control.resume_children()
                self.paused = False
            self._hold_until_key()
            self.active = False
            self._running = False
            for t in self._threads:
                if t is not threading.current_thread():
                    t.join(timeout=1)
            self._uninstall()
            self._mouse_reporting(False)
            try:
                if self._live is not None:
                    self._live.stop()
            except Exception:
                pass
            try:
                self._key_reader.close()
            except Exception:
                pass
            if self._fdcap is not None:
                self._fdcap.stop()
            if dump_tail:
                self._dump_tail()
            self._unblock_waiters()
            set_ui(None)

    def _hold_until_key(self):
        """
        Keep the windows on screen after the run ended (e.g. ``-e``) so the results can be read
        and scrolled; skipped when the user is leaving on purpose.
        """
        if not (self.hold_on_exit and self._use_threads and self._running) or self._interrupted:
            return
        if time.monotonic() - self._last_input < 1.5:  # user just answered a prompt (e.g. "Exit")
            return
        if not any(l.strip() for l in self.final.snapshot() + self.jit.snapshot()):
            return
        with self.lock:
            self.mode, self.focus = "hold", "final"
            self._hold_event.clear()
        self.mark_dirty()
        try:
            while self._running and not self._hold_event.wait(0.1):
                pass
        except KeyboardInterrupt:
            pass

    def _dump_tail(self, n=60):
        """Leave the last results on the normal screen so nothing is lost on exit."""
        try:
            out = self._out or self._orig_stdout
            src = self.final if any(l.strip() for l in self.final.snapshot()) else self.main
            lines = [l for l in src.snapshot() if l.strip()][-n:]
            if lines:
                out.write("\n".join(lines) + "\x1b[0m\n")
            logs = [l for l in self.logs.snapshot() if l.strip()]
            if not self.logs_enabled and any("Traceback" in l for l in logs):
                # logging is off, so a traceback is an unexpected crash: don't lose it
                out.write("\x1b[31m--- error output ---\x1b[0m\n" + "\n".join(logs[-25:]) + "\x1b[0m\n")
            out.flush()
        except Exception:
            pass

    def _unblock_waiters(self):
        self._answers.put(None)
        self._keys.put(None)

    def _tty_fd(self):
        try:
            return (self._out or self._orig_stdout).fileno()
        except Exception:
            return None

    # --------------------------------------------------- stdout/input capture
    def _install(self):
        self._saved["input"] = builtins.input
        self._saved["system"] = os.system
        if self._python_level_streams():  # no pty (Windows/tests): also swap the python objects
            sys.stdout = PanelStream(self.router, self.mark_dirty, fileno=self._tty_fd())
            sys.stderr = PanelStream(self.logs, self.mark_dirty, fileno=self._tty_fd())
        builtins.input = self.input
        os.system = self._system
        self._disable_spinners()
        self._attach_logging()
        threading.Thread(target=scandesc.prewarm, name="pk-tui-prewarm", daemon=True).start()

    def _disable_spinners(self):
        """Halo binds the *original* stdout, which the panels have taken over (on Windows writing to
        it fails with "[WinError 1] Incorrect function", breaking e.g. the login download). The
        panels show progress themselves, so ``@PKHalo`` gets a no-op spinner while the UI is up.
        ENABLE_SPINNER is left alone: OutputControls hides "[+]" progress lines when it is False."""
        try:
            import PKDevTools.classes.PKHalo as pkHalo
        except Exception:
            return
        self._saved["halo"] = pkHalo.Halo
        pkHalo.Halo = _NoSpinner

    def _restore_spinners(self):
        saved = self._saved.pop("halo", None)
        if saved is not None:
            import PKDevTools.classes.PKHalo as pkHalo
            pkHalo.Halo = saved

    def _python_level_streams(self):
        """Pipes report isatty() false, so on Windows sys.stdout is swapped for a tty-looking stream."""
        return self._fdcap is None or getattr(self._fdcap, "mode", "pty") == "pipe"

    def _uninstall(self):
        sys.stdout, sys.stderr = self._orig_stdout, self._orig_stderr
        if "input" in self._saved:
            builtins.input = self._saved["input"]
        if "system" in self._saved:
            os.system = self._saved["system"]
        self._restore_spinners()
        self._detach_logging()

    def _attach_logging(self):
        self._log_handler = _LogHandler(self)
        loggers = [logging.getLogger()]
        loggers += [l for l in logging.root.manager.loggerDict.values() if isinstance(l, logging.Logger)]
        for lg in loggers:
            for h in list(lg.handlers):
                if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) \
                        and self._is_std_stream(getattr(h, "stream", None)):
                    self._swapped_handlers.append((h, h.stream))
                    h.setStream(self._devnull())  # our compact handler replaces the raw one
        # PKDevTools adds a fresh stdout/stderr StreamHandler on every default_logger() call;
        # refuse those while the TUI is up (our compact handler already shows every record).
        ui = self
        self._orig_add_handler = logging.Logger.addHandler

        def add_handler(logger_self, h):
            if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) \
                    and ui._is_std_stream(getattr(h, "stream", None)):
                return
            return ui._orig_add_handler(logger_self, h)
        logging.Logger.addHandler = add_handler
        logging.getLogger().addHandler(self._log_handler)
        try:
            from PKDevTools.classes.log import default_logger
            inner = default_logger()
            inner = getattr(inner, "logger", inner)
            if hasattr(inner, "addHandler") and self._log_handler not in getattr(inner, "handlers", []) \
                    and not getattr(inner, "propagate", True) is True:
                inner.addHandler(self._log_handler)
        except Exception:
            pass

    def _devnull(self):
        if getattr(self, "_null", None) is None:
            self._null = open(os.devnull, "w")
        return self._null

    def _is_std_stream(self, stream):
        if stream is None:
            return False
        if stream in (self._orig_stdout, self._orig_stderr, sys.__stdout__, sys.__stderr__):
            return True
        try:
            return stream.fileno() in (1, 2)
        except Exception:
            return False

    def _detach_logging(self):
        if getattr(self, "_orig_add_handler", None) is not None:
            logging.Logger.addHandler = self._orig_add_handler
            self._orig_add_handler = None
        for h, stream in self._swapped_handlers:
            try:
                h.setStream(stream)
            except Exception:
                pass
        self._swapped_handlers = []
        if self._log_handler is not None:
            for lg in [logging.getLogger()] + [l for l in logging.root.manager.loggerDict.values()
                                               if isinstance(l, logging.Logger)]:
                try:
                    lg.removeHandler(self._log_handler)
                except Exception:
                    pass

    def _system(self, command):
        """os.system replacement: screen-only commands are absorbed, others suspend the UI."""
        cmd = str(command).strip().lower()
        if cmd in ("clear", "cls"):
            self.emit("clear", "cmd")
            return 0
        if cmd.startswith(("setterm", "color ")):
            return 0
        with self.suspended():
            return self._saved["system"](command)

    def run_in_windows(self, command, title="", activity="monitor"):
        """Run a long-lived console command (a child PKScreener such as the market monitor) *inside* the
        windows instead of handing it the whole terminal: its output - cursor-up redraws and clears
        included - fills the Final Results window under ``title``, the controls offer "Stop <activity>"
        (SIGINT, same as Ctrl+C) and the UI stays on screen. Returns the command's exit status."""
        self.begin_report(title)
        previous, self.activity = self.activity, activity
        self.emit("ch", "final")
        try:
            return (self._saved.get("system") or os.system)(command)
        finally:
            self.emit("ch", "")
            self.emit("phase", "command")
            self.sync(timeout=2.0)          # the command's last output reaches its window before we move on
            self.activity = previous
            self.mark_dirty()

    class _Suspend:
        def __init__(self, ui):
            self.ui = ui

        def __enter__(self):
            ui = self.ui
            ui._suspended = True
            ui._mouse_reporting(False)
            try:
                ui._live.stop()
            except Exception:
                pass
            ui._key_reader.close()
            if ui._fdcap is not None:
                ui._fdcap.restore()
            if ui._python_level_streams():
                sys.stdout, sys.stderr = ui._orig_stdout, ui._orig_stderr
            return ui

        def __exit__(self, *exc):
            ui = self.ui
            ui._key_reader.open()
            if ui._fdcap is not None:
                ui._fdcap.resume()
            if ui._python_level_streams():
                sys.stdout = PanelStream(ui.router, ui.mark_dirty, fileno=ui._tty_fd())
                sys.stderr = PanelStream(ui.logs, ui.mark_dirty, fileno=ui._tty_fd())
            try:
                ui._live.start()
            except Exception:
                pass
            ui._mouse_reporting(True)
            ui._suspended = False
            ui.mark_dirty()

    def suspended(self):
        return PKTui._Suspend(self)

    # ------------------------------------------------------------ public API
    def emit(self, kind, value=""):
        """Send an in-band routing marker (ordered with the surrounding output)."""
        if kind == "phase":
            self.cur_phase = value
        try:
            sys.stdout.write(marker(kind, value))
            sys.stdout.flush()
        except Exception:
            self.router.write(marker(kind, value))

    def sync(self, timeout=1.0):
        """Block until everything printed so far has been routed to its window."""
        token = uuid.uuid4().hex[:12]
        self.emit("sync", token)
        return self.router.wait_sync(token, timeout)

    QR_MIN_BODY = 28    # smaller terminals cannot spare 16 rows for the QR window and still show results

    def qr_fits(self):
        """The UPI QR code is shown only when the ``showQrCode`` config flag is on; the Banner window is then
        made tall enough for it (see metrics)."""
        return self.show_qr

    BANNER_REFRESH_SECS = float(os.environ.get("PKSCREENER_BANNER_REFRESH", "60"))
    BANNER_ART_EVERY = 5     # every 5th refresh also picks a new random banner art

    def refresh_banner(self, text):
        """
        Re-render the banner at the top of the Banner window in place (market status keeps changing).
        Same size -> only the lines change, so a window size the user chose stays; a different size
        (new art) fits the window to the banner again, like any newly rendered banner.
        """
        from rich.cells import cell_len
        from pkscreener.classes.tui.pinning import banner_end, normalised_lines
        from pkscreener.classes.tui.menu_model import strip_ansi
        if not text or text == self.banner_text:
            return False
        old = self.banner_text
        new_lines = normalised_lines(text)
        while new_lines and not strip_ansi(new_lines[-1]).strip():
            new_lines.pop()
        count = banner_end(self.main.snapshot(), old)
        if count:                                           # the old banner is still at the top
            self.main.replace_head(count, new_lines)
        old_rows, old_widest = self.banner_rows, max([cell_len(strip_ansi(l)) for l in normalised_lines(old)] + [0])
        widest = max([cell_len(strip_ansi(l)) for l in new_lines] + [0])
        if (len(new_lines), widest) == (old_rows, old_widest):
            self.banner_text = text                         # same footprint: keep the user's sizes
        else:
            self.set_banner(text)
        self.mark_dirty()
        return True

    def _banner_loop(self):
        """Every BANNER_REFRESH_SECS ask the provider for a fresh banner (never blocks the UI)."""
        n = 0
        waited = 0.0
        while self._running:
            time.sleep(0.25)
            waited += 0.25
            if waited < self.BANNER_REFRESH_SECS or self._suspended or self.banner_provider is None:
                continue
            waited = 0.0
            n += 1
            try:
                text = self.banner_provider(n % self.BANNER_ART_EVERY == 0)
                if text and self._running:
                    self.refresh_banner(text)
            except Exception:
                pass

    def set_banner(self, text):
        """A banner was rendered: remember it (pinned/copied) and fit the Banner window to it."""
        from rich.cells import cell_len
        from pkscreener.classes.tui.pinning import normalised_lines
        from pkscreener.classes.tui.menu_model import strip_ansi
        self.banner_text = text
        rows = normalised_lines(text)
        while rows and not strip_ansi(rows[-1]).strip():
            rows.pop()
        self.banner_rows = len(rows)
        widest = max([cell_len(strip_ansi(l)) for l in normalised_lines(text)] + [0])
        # border + padding, plus the room the UPI QR code takes at the right of the window
        if self.main_user_sized:
            self.main_w_user = None                         # the user's Banner|Live split wins over the banner's width
        else:
            self.main_w_user = widest + 4 + (upiqr.size()[0] + 1 if self.qr_fits() else 0) if widest else None
        self._geom = None
        self.mark_dirty()

    def fit_banner_to_mode(self):
        """Results (or the monitor) on screen -> the shortest banner art, so the Final window gets the height;
        a scan or a menu -> the regular (random) art again. Needs a ``banner_provider(new_art, compact)``."""
        provider = self.banner_provider
        want = bool(self.results_mode)
        if provider is None or want == self._banner_compact:
            return False
        try:
            text = provider(not want, want)
        except Exception:
            return False
        self._banner_compact = want
        if text:
            self.refresh_banner(text)
        return True

    def scan_summary(self):
        """Overall progress/metrics line shown in the Banner & Progress window when a scan ends."""
        t0 = self._pipe_t0 if (self._pipe_stages > 1 and self._pipe_t0) else self._scan_t0
        secs = time.monotonic() - t0 if t0 else 0.0
        found, total = self.jit_count, self.jit_total
        text = f"  ✔ Scan complete: {found} found"
        if total:
            text += f" of {total} stocks ({100.0 * found / total:.1f}%)"
        if secs > 0:
            text += f" in {secs:.1f}s"
            if total:
                text += f"  ·  {total / secs:.1f} stocks/s"
        if self._pipe_stages > 1:
            text += f"  ·  {self._pipe_stages} piped scans, found = last scan"
        return text

    def begin_scan(self, total=0):
        """A scan starts: fresh live-results window, output goes to the banner/progress window."""
        self.jit.clear()
        self.scroll["jit"].reset()
        self.jit_count = 0
        self.jit_total = total
        self._scan_t0 = time.monotonic()
        if total:
            if self._in_pipe and self._pipe_total:
                self.jit_total = self._pipe_total          # a later step of the chain: keep the universe
                self._pipe_stages += 1
            else:
                self._pipe_total, self._pipe_t0, self._pipe_stages = total, self._scan_t0, 1
        self.jit.write(jit_header() + "\n")
        if not self.monitor_mode:
            self.walk.on_scan_start()
        self.status = ""
        self.in_final = False
        self._live_rows, self._live_at = [], 0.0
        self.results_mode = self.monitor_mode   # a scan needs room for banner/progress and live results again
                                                # (the monitor keeps its dashboard big instead)
        self.fit_banner_to_mode()
        self.defer_results = False
        self._geom = None
        self.emit("phase", "scan")
        self.mark_dirty()

    def begin_final(self, defer=False):
        """Result tables follow: replace the previous final results (top-anchored).

        ``defer=True`` is for a piped scan step that is followed by another one: only its progress
        metrics are reported; the Final window is left alone until the last step has run.
        """
        self.in_final = True        # keep the Command transcript while the outcome is reported
        self.defer_results = bool(defer)
        if not defer and not self.monitor_mode:
            self.walk.on_final()
        if self._scan_t0 is not None:                       # overall metrics, next to the progress bar
            self.emit("ch", "main")
            try:
                sys.stdout.write("\n" + self.scan_summary() + "\n")
                sys.stdout.flush()
            except Exception:
                self.router.write("\n" + self.scan_summary() + "\n")
            self.emit("ch", "")
            self.status = self.scan_summary().strip()   # stays visible in the header once the banner window shrinks
            self._scan_t0 = None
        self._in_pipe = bool(defer)
        if not defer:
            self._pipe_total, self._pipe_t0, self._pipe_stages = None, None, 0
        if defer:
            self.emit("phase", "command")
            return
        if not self.monitor_mode and not self.keep_final:   # the monitor's dashboard / an analysis run's tables stay
            self.emit("clear", "final")
        # The Final window holds only the "You chose" line and the result tables (no banner).
        self.results_mode = True    # results get the screen: top windows shrink to the banner height
        self.fit_banner_to_mode()
        self._geom = None
        # Everything that is not a result table (completion notes, "saved to Excel", next menus)
        # is static text of the Command window.
        self.emit("phase", "command")

    def begin_report(self, title=""):
        """Information (help, config, update check ...) is about to be shown: it gets the full-width Final
        Results window - like the result tables of a scan - and the top windows shrink to the banner."""
        self.in_final = True
        self.defer_results = False
        self.emit("clear", "final")
        self.results_mode = True
        self.fit_banner_to_mode()
        self._geom = None
        self.status = title
        self.mark_dirty()

    def jit_result(self, row, n=None):
        """A stock was found: add one line to the live-results window."""
        self.jit_count = n if n is not None else self.jit_count + 1
        self.walk.on_live_row(self.jit_count)
        self.jit.write(format_jit_row(row, self.jit_count) + "\n")
        if self.monitor_mode and self.monitor_live_hook is not None and self._last_stage():
            # live results merge into the dashboard in the Final window, at most twice a second
            self._live_rows.append(dict(row or {}))
            now = time.monotonic()
            if now - self._live_at >= 0.5:
                self._live_at = now
                try:
                    self.monitor_live_hook(list(self._live_rows))
                except Exception:
                    pass
        self.mark_dirty()

    def _last_stage(self):
        """False while an earlier scan of a piped chain runs: its stocks are only candidates for the next
        step, not the result the dashboard widget stands for."""
        if self.monitor_stages_hook is None:
            return True
        try:
            return max(1, self._pipe_stages) >= int(self.monitor_stages_hook())
        except Exception:
            return True

    def publish_menu(self, title, items, default=None):
        """Called by the menu renderer right before the app asks for a choice."""
        with self.lock:
            self.pending_menu = MenuList(items, default=default, title=title)

    def discard_pending_menu(self):
        with self.lock:
            self.pending_menu = None

    def input(self, prompt=""):
        """Replacement for builtins.input - answered inside the Command window."""
        if not self.active:
            return self._saved.get("input", input)(prompt)
        if self.monitor_mode and self.monitor_prompt_hook is not None:
            answer = self.monitor_prompt_hook(prompt)        # -m runs unattended: take the default
            if answer is not NotImplemented:
                return answer
        plain = strip_ansi(prompt).strip()
        # everything printed before this prompt is instruction text for it: route it to the
        # command window and wait until the (asynchronous) reader has caught up.
        self.in_final = False
        self.emit("phase", "command")
        self.sync()
        with self.lock:
            if self.side_visible:                   # results are in: the user's Debug/Live window closes
                self.side_visible = False
                self._geom = None
                if self.focus == "side":
                    self.focus = "cmd"
            menu, self.pending_menu = self.pending_menu, None
            confirm = is_confirm_prompt(plain)
            if confirm:
                menu = None
            elif menu is None:
                # Not published by menus(): recover Y/N questions or printed "key > label" lists
                menu = parse_yes_no(plain)
                if menu is None:
                    listed = parse_listed_items(self.cmd.snapshot())
                    if len(listed) >= 2:
                        menu = MenuList(listed, default=parse_default(plain), title=plain)
            self._drain(self._answers)
            if menu is not None:
                self.menu, self.mode = menu, "menu"
            else:
                self.text, self.mode = _TextState(plain, parse_default(plain), confirm), "text"
            self._prompt_kind = walkthrough.classify_prompt(plain, [i.key for i in menu.items] if menu is not None else None)
            if not self.monitor_mode:
                self.walk.on_prompt(self._prompt_kind)
            self.focus = "cmd"
            self.scroll["cmd"].reset()
        self.mark_dirty()
        try:
            value = self._wait(self._answers)
        finally:
            with self.lock:
                self.mode, self.menu, self.text = "busy", None, None
            self.mark_dirty()
        self._last_input = time.monotonic()
        if value is None:
            raise EOFError("PKScreener UI closed")
        answer = value or (menu.result() if menu is not None else "")
        label = next((i.label for i in menu.items if i.key.upper() == str(answer).upper()), None) if menu is not None else None
        self.walk.on_answer(self._prompt_kind, answer, label)
        echo = plain.rstrip(":> ").strip()
        if echo:
            self.cmd.write(f"\x1b[90m  » {echo}: {value or '(default)'}\x1b[0m\n")
        return value

    def read_key(self, timeout=None):
        """Block for the next key (used by time travel)."""
        with self.lock:
            self.mode = "keypress"
            self.focus = "cmd"
            self._drain(self._keys)
        self.mark_dirty()
        try:
            return self._wait(self._keys, timeout)
        finally:
            with self.lock:
                if self.mode == "keypress":
                    self.mode = "busy"

    def set_key_panel(self, rows):
        """rows: list of (rich style, text) shown in the Command window during read_key."""
        with self.lock:
            self.key_panel = list(rows)
        self.mark_dirty()

    def busy_actions(self):
        what = self.activity or "scan"
        # A login has no worker processes to freeze, so only a scan can be paused.
        pause = [("P", f"Resume {what}" if self.paused else f"Pause {what}")] if what == "scan" else []
        return pause + [("S", f"Stop {what}  (same as Ctrl+C)"),
                ("D", "Debug/Live window: " + ("Hide" if self.side_shown() else "Show")),
                ("L", "Side window: " + ("Live results" if self.show_logs else "Debug logs")),
                ("Tab", "Focus next window"),
                ("F5", "All navigation keys")]

    # --------------------------------------------------------------- waiting
    @staticmethod
    def _drain(q):
        try:
            while True:
                q.get_nowait()
        except queue.Empty:
            pass

    def _wait(self, q, timeout=None):
        deadline = None if timeout is None else time.time() + timeout
        while True:
            try:
                return q.get(timeout=0.1)
            except queue.Empty:
                if deadline is not None and time.time() >= deadline:
                    return None
                if not self.active:
                    return None

    # ------------------------------------------------------------------ keys
    def _key_loop(self):
        while self._running:
            if self._suspended:
                time.sleep(0.05)
                continue
            try:
                key = self._key_reader.read_key(0.1)
            except Exception:
                time.sleep(0.1)
                continue
            if key:
                self.handle_key(key)

    def handle_key(self, key):
        """Single entry point for every key press (unit-testable)."""
        with self.lock:
            if key == "CTRL_C":
                self._interrupted = True
                self.on_stop()
                return
            if key.startswith("MOUSE:"):
                if self._mouse(key) != "hover":           # a plain pointer move redraws only if the tooltip changed
                    self.mark_dirty()
                return
            if key == "ESC" and self._walk_tip_on_screen():
                self.walk.dismiss()              # Esc closes the walkthrough tip at any time
                self.mark_dirty()
                return
            if key in ("CHAR:n", "CHAR:N") and self.walk.is_moving() and self.focus == "cmd" \
                    and self.mode not in ("menu", "text", "keypress", "hold"):
                self.walk.advance()              # N: next tip of a running scan or a result page
                self.mark_dirty()
                return
            if self.tooltip:
                self._set_tooltip(None)
            self.walk.on_key()
            if self.mode != "keypress" and self._help_key(key):
                self.mark_dirty()
                return
            key = {"CTRL_U": "PGUP", "CTRL_D": "PGDN"}.get(key, key)
            if key in ("MUP", "MDOWN", "MLEFT", "MRIGHT") and self.mode != "keypress":
                self._resize_key(key)
                self.mark_dirty()
                return
            if self.mode == "keypress":
                self._keys.put(key)
                return
            if key in ("F1", "F2", "F3", "F4"):
                self.focus = WINDOWS[int(key[1]) - 1]
                if self.focus == "side" and self.monitor_mode:
                    self.focus = "final"            # the live results live in the Final window now
                elif self.focus == "side" and not self.side_visible:
                    self.set_side_visible(True)     # F3 asks for it: show it (only while something runs)
                    if not self.side_visible:
                        self.focus = "cmd"
            elif key in ("TAB", "BACKTAB"):
                self._cycle_focus(-1 if key == "BACKTAB" else 1)
            elif key == "CTRL_L":
                self._toggle_side()
            elif self.mode == "hold":
                self._hold_key(key)
            elif self.focus != "cmd":
                self._window_key(key)
            elif self.mode == "menu" and self.menu is not None:
                self._menu_key(key)
            elif self.mode == "text" and self.text is not None:
                self._text_key(key)
            else:
                self._busy_key(key)
        self.mark_dirty()
        self._logs_if_wanted()

    def _logs_if_wanted(self):
        """Logging stays off until the Debug Logs window is shown (D / L / Ctrl+L / F3); then switch it on once."""
        if self.logs_enabled or self._logs_requested:
            return
        if not (self.side_mode == "logs" and self.side_shown()):
            return
        self._logs_requested = True
        hook = self.on_logs_wanted
        if hook is None:
            self.logs_enabled = True
            return

        def turn_on():
            try:
                hook()
            finally:
                self.logs_enabled = True
                self.mark_dirty()
        threading.Thread(target=turn_on, daemon=True, name="pk-tui-logs-on").start()   # key handling holds the UI lock

    def _toggle_side(self):
        """Ctrl+L: show the Debug/Live window when hidden, else switch it between Debug Logs and Live Results."""
        if not self.side_shown() and not self.monitor_mode:
            self.set_side_visible(True)
            return
        self.side_mode = "jit" if self.side_mode == "logs" else "logs"

    def _windows(self):
        return tuple(w for w in WINDOWS if not (w == "side" and not self.side_shown()))

    def _cycle_focus(self, step):
        order = self._windows()
        i = order.index(self.focus) if self.focus in order else 0
        self.focus = order[(i + step) % len(order)]

    def _window_key(self, key):
        """Arrow/page/home/end keys scroll the focused (non-command) window; Esc returns."""
        if key == "ESC" and self.chart is not None and self.focus == "main":
            self.close_chart()                                # Esc closes the chart: the Progress window comes back
            return
        if self.focus == "final" and self._final_nav(key):
            self.mark_dirty()
            return
        if self.focus == "main" and self.chart is not None and self._chart_key(key):
            self.mark_dirty()
            return
        if key == "ESC":
            self.focus = "cmd"
            return
        if key == "ENTER" and self.focus == "side":
            self.side_mode = "jit" if self.side_mode == "logs" else "logs"      # Live results <-> Debug logs
            return
        key = self._alias(key)
        if key in ("CHAR:<", "CHAR:>", "CHAR:+", "CHAR:-", "CHAR:="):
            self._grow(self.focus, {"<": -1, ">": 1}.get(key[5:], 0), {"+": 1, "=": 1, "-": -1}.get(key[5:], 0))
            return
        self._scroll_for(self.focus).handle_key(key)

    def _help_key(self, key):
        """F5 (or ? outside text entry) toggles the navigation help; Esc/Enter close it."""
        typing = self.focus == "cmd" and self.mode in ("menu", "text")
        if key == "F5" or (key == "CHAR:?" and not typing):
            self.show_help = not self.show_help
            return True
        if self.show_help:
            if key in ("ESC", "ENTER"):
                self.show_help = False
            elif key in ("CHAR:t", "CHAR:T"):
                self.walk.toggle()           # tips on/off (modal sheet: no typing conflict)
                self.status = "Tips " + ("on" if self.walk.active else "off")
            return True          # modal: other keys do nothing while the help is open
        return False

    ALIASES = {"CHAR:k": "UP", "CHAR:j": "DOWN", "CHAR:h": "LEFT", "CHAR:l": "RIGHT", "CHAR:g": "HOME",
               "CHAR:G": "END", "CHAR:b": "PGUP", "CHAR: ": "PGDN"}

    @classmethod
    def _alias(cls, key):
        """Keys for keyboards without PgUp/PgDn/Home/End (Mac): j/k h/l g/G b/space, Ctrl+U/D."""
        return cls.ALIASES.get(key, key)

    # ------------------------------------------------------- resize + mouse
    def _geometry(self):
        if self._geom is None:
            size = self._console.size if self._console else None
            self._geom = self.metrics(size.width if size else 160, size.height if size else 48)
        return self._geom

    def _freeze(self, m):
        """The user takes over the layout: from now on nothing resizes by itself (a menu, a scan or arriving results
        no longer change the window sizes), only the user's later resizes do."""
        if self.cmd_w_user is None:
            self.cmd_w_user = m["cmd_w"]
        if not self.main_user_sized and self.side_shown():
            self.main_frac = min(0.85, max(0.15, m["main_w"] / max(1, m["main_w"] + m["side_w"])))
            self.main_user_sized = True
            self.main_w_user = None
        if self.top_h_user is None:
            self.top_h_user = m["top_h"]

    def _grow(self, window, dw, dh):
        """Make ``window`` wider/narrower (dw) and taller/shorter (dh) by one step."""
        m = dict(self._geometry())
        self._freeze(m)
        step_w, step_h = 4, 2
        rest = m["main_w"] + m["side_w"]
        if dw:
            if window == "cmd":
                self.cmd_w_user = m["cmd_w"] + dw * step_w
                self._cmd_manual = True
            elif window in ("main", "side"):
                new_main = m["main_w"] + (dw if window == "main" else -dw) * step_w
                self.main_frac = min(0.85, max(0.15, new_main / max(1, rest)))
                self.main_user_sized = True        # the user's size wins, also over every later banner
                self.main_w_user = None
                self.cmd_w_user = self.cmd_w_user or m["cmd_w"]
        if dh:
            delta = dh * step_h * (-1 if window == "final" else 1)
            self.top_h_user = m["top_h"] + delta
            self._cmd_manual = True
        self._geom = None
        self.save_layout()

    def _resize_key(self, key):
        """Shift/Alt/Ctrl+arrows resize the focused window."""
        if key in ("MLEFT", "MRIGHT"):
            dw = 1 if key == "MRIGHT" else -1
            self._grow(self.focus, -dw if self.focus == "side" else dw, 0)   # side's free edge is its left one
        else:
            up = key == "MUP"
            self._grow(self.focus, 0, (1 if up else -1) if self.focus == "final" else (-1 if up else 1))

    def window_at(self, x, y):
        m = self._geometry()
        if 3 <= y < 3 + m["top_h"]:
            return "cmd" if x < m["cmd_w"] else ("main" if (x < m["cmd_w"] + m["main_w"] or not self.side_shown()) else "side")
        if 3 + m["top_h"] <= y < 3 + m["top_h"] + m["final_h"]:
            return "final"
        return None

    def _mouse(self, key):
        """SGR mouse: wheel scrolls the window under the pointer, click focuses, borders drag."""
        try:
            _, b, x, y, kind = key.split(":")
            b, x, y = int(b), int(x) - 1, int(y) - 1
        except ValueError:
            return
        m = self._geometry()
        if b & 32 and b & 3 == 3 and not b & 64:              # the pointer moved, no button held
            self._note_input("hover")
            self._hover(x, y)
            return "hover"
        if kind != "m":                                       # a release must not undo what the press just showed
            self._set_tooltip(None)
        self._note_input("wheel" if b & 64 else "click" if kind == "M" and not b & 32 else None)
        if b & 64:                                            # wheel
            win = self.window_at(x, y)
            base = b & 67
            if win == "cmd" and self.mode == "menu" and self.menu is not None and base in (64, 65) and not b & 4 \
                    and self.menu.page_count() > 1:
                self.menu.turn_page(1 if base == 65 else -1)  # the options are paged: the wheel turns the page
                return
            if win and base in (64, 65, 66, 67):
                st = self._scroll_for(win)
                horizontal = base in (66, 67) or bool(b & 4)  # shift+wheel scrolls sideways
                amount = 3 if base in (65, 67) else -3
                (st.scroll_h(amount * 3) if horizontal else st.scroll_v(amount))
            return
        if kind == "m":                                       # release
            if self._drag:
                self._drag = None
                self.save_layout()                            # the border was dragged: remember the new sizes
            return
        in_top = 3 <= y < 3 + m["top_h"]
        if b & 32:                                            # motion with a button held
            self._drag_to(x, y)
            return
        if b & 3 == 0:                                        # left press
            if self._walk_tip_contains(x, y):
                self.walk.click()                             # next tip, or closes after the last one
                return
            if in_top and x in (m["cmd_w"] - 1, m["cmd_w"]):
                self._drag = "v1"
            elif in_top and self.side_shown() and x in (m["cmd_w"] + m["main_w"] - 1, m["cmd_w"] + m["main_w"]):
                self._drag = "v2"
            elif y in (3 + m["top_h"] - 1, 3 + m["top_h"]):
                self._drag = "h"
            else:
                self._drag = None
                win = self.window_at(x, y)
                if win and self.mode != "hold":
                    self.focus = win
                elif win:
                    self.focus = win
                if win == "cmd" and self.mode == "menu" and self.menu is not None:
                    self._menu_click(y)
                if win == "final" and self.results_mode:
                    self._final_click(y, m)
                if win in self._seen:
                    self._hover(x, y)       # a click explains a scan code too: consoles that do not report plain
                                            # pointer moves (hover) still get the tooltip

    # ------------------------------------------------------- result rows & charts
    _CHART_KEYS = {"CHAR:1": "1D", "CHAR:d": "1D", "CHAR:D": "1D", "CHAR:2": "1W", "CHAR:w": "1W", "CHAR:W": "1W",
                   "CHAR:3": "1M", "CHAR:m": "1M", "CHAR:M": "1M"}

    def _final_symbol_rows(self):
        """Buffer indexes of the Final Results rows that name a symbol (the table rows, not headers or notes)."""
        lines = self.final.snapshot(stable=True)
        return [i for i, line in enumerate(lines) if charts.symbol_of_row(line)]

    def _final_symbol(self, index):
        lines = self.final.snapshot(stable=True)
        return charts.symbol_of_row(lines[index]) if index is not None and 0 <= index < len(lines) else None

    def _final_select(self, index):
        """Highlight a result row and scroll it into view."""
        self.final_sel = index
        st = self.scroll["final"]
        if index is None:
            return
        if index < st.top:
            st.top, st.following = index, False
        elif st.height and index >= st.top + st.height:
            st.top, st.following = index - st.height + 1, False
        self._geom = None

    def _final_nav(self, key):
        """Up/Down move the highlight from one result row to the next; Enter opens that row's chart."""
        if key not in ("UP", "DOWN", "ENTER"):
            return False
        rows = self._final_symbol_rows()
        if not rows:
            return False                                      # no results yet: the window scrolls as before
        if key == "ENTER":
            if self.final_sel is None or self.final_sel not in rows:
                self._final_select(rows[0])
            symbol = self._final_symbol(self.final_sel)
            if symbol:
                self.open_chart(symbol)
            return True
        if self.final_sel is None or self.final_sel not in rows:
            self._final_select(rows[0] if key == "DOWN" else rows[-1])
        else:
            i = rows.index(self.final_sel)
            self._final_select(rows[min(len(rows) - 1, i + 1)] if key == "DOWN" else rows[max(0, i - 1)])
        return True

    def _final_decorate(self, lines):
        """The highlighted result row is drawn reversed; everything else is untouched."""
        if self.final_sel is None or not (0 <= self.final_sel < len(lines)):
            return lines
        out = list(lines)
        raw = out[self.final_sel]
        out[self.final_sel] = "\x1b[7m" + raw.replace("\x1b[0m", "\x1b[0m\x1b[7m") + "\x1b[0m"
        return out

    def _final_click(self, y, m):
        """Click a result row: highlight it; click the highlighted row again to open its chart."""
        row = y - (4 + m["top_h"])                            # first body row of the Final window is screen row 4+top_h
        visible = self._final_visible or []
        if not (0 <= row < len(visible)):
            return
        lines = self.final.snapshot(stable=True)
        if not charts.symbol_of_row(visible[row]) or visible[row] not in lines:
            return
        index = lines.index(visible[row])
        if index == self.final_sel:
            self.open_chart(charts.symbol_of_row(visible[row]))
        else:
            self._final_select(index)
        self.mark_dirty()

    def open_chart(self, symbol):
        """The chart of ``symbol`` in place of the Progress window: loads on a worker, live ticks while the market is open."""
        from PKDevTools.classes import Archiver
        self.chart = chart_view.ChartPane(symbol, Archiver.get_user_data_dir(), self.tick_feed, on_change=self.mark_dirty)
        self.focus = "main"
        threading.Thread(target=self.chart.load, name="chart-load", daemon=True).start()
        self._start_ticks()
        self._geom = None
        self.mark_dirty()

    def close_chart(self):
        self.chart = None
        self._stop_ticks()
        self.focus = "final"
        self._geom = None
        self.mark_dirty()

    def _chart_key(self, key):
        period = self._CHART_KEYS.get(key)
        if period is None or self.chart is None:
            return False
        self.chart.set_period(period)
        return True

    def _start_ticks(self):
        if self._tick_stop is not None:
            return
        self._tick_stop = threading.Event()
        threading.Thread(target=self._tick_loop, args=(self._tick_stop,), name="chart-ticks", daemon=True).start()

    def _stop_ticks(self):
        if self._tick_stop is not None:
            self._tick_stop.set()
            self._tick_stop = None

    def _tick_loop(self, stop):
        """Polls ticks.json while a chart is open (the feed itself only asks during market hours)."""
        while not stop.is_set():
            try:
                if self.tick_feed.poll():
                    self.mark_dirty()
            except Exception:
                pass
            stop.wait(2.0)

    def _menu_click(self, y):
        """Click on the Command window's menu: highlight an option, press its highlighted one to choose it,
        or click the page line to turn the page. Rows: the Command panel's first content row is screen row 4."""
        row = y - 4
        hits = self.menu_hits or {}
        if row == hits.get("page_row"):
            self.menu.turn_page(1)
            return
        for r, idx in hits.get("options", []):
            if r == row:
                if self.menu.index == idx:
                    self._answers.put(self.menu.result())
                else:
                    self.menu.index = idx
                    self.menu.buffer = ""
                return

    def _note_input(self, kind):
        """First wheel / click / hover of the session: tell the usage analytics the console delivers it (silent)."""
        if not kind or kind in self._input_seen:
            return
        self._input_seen.add(kind)
        if self._use_threads:
            try:
                from pkscreener.classes.PKAnalytics import PKAnalyticsService
                PKAnalyticsService().track_console_input(kind)
            except Exception:
                pass

    def _walk_tip_on_screen(self):
        return self._walk_overlay is not None and self.walk.current is not None

    def _walk_tip_contains(self, x, y):
        if not self._walk_tip_on_screen() or self._walk_overlay.box is None:
            return False
        bx, by, bw, bh = self._walk_overlay.box
        return bx <= x < bx + bw and by <= y < by + bh

    def _set_tooltip(self, tip):
        old = self.tooltip["key"] if self.tooltip else None
        if (tip["key"] if tip else None) == old:
            return
        self.tooltip = tip
        self.mark_dirty()

    @staticmethod
    def _cell_to_char_index(text, target_cell):
        """Map a 0-based terminal display cell column to a character index in ``text``."""
        if target_cell < 0:
            return -1
        from rich.cells import cell_len
        cell = 0
        for idx, ch in enumerate(text):
            w = cell_len(ch)
            if w == 0:
                continue
            if cell <= target_cell < cell + w:
                return idx
            cell += w
        return len(text)


    def _hover(self, x, y):
        """Rest the pointer on a scan code (P_1_1_12, X_12_9 ...) or a notation (Sideways, (B)(1M), Ⓑ, BO: ...) in the
        Progress, Debug/Live or Final window: say what it means."""
        tip = None
        try:
            win = self.window_at(x, y)
            if win in self._seen:
                m = self._geometry()
                visible, hscroll = self._seen[win]
                top = 3 if win != "final" else 3 + m["top_h"]
                left = {"main": m["cmd_w"], "side": m["cmd_w"] + m["main_w"]}.get(win, 0)
                row = y - top - 1                             # inside the border
                if 0 <= row < len(visible):
                    plain = strip_ansi(visible[row])
                    cell_col = x - left - 2 + hscroll
                    col = self._cell_to_char_index(plain, cell_col)
                    code = scandesc.code_at(plain, col)
                    text = scandesc.describe(code) if code else None
                    if text:
                        tip = {"key": (code, row), "lines": [code] + wrap_tooltip(text), "x": x + 1, "y": y + 1}
                    else:       # not a scan code: a short code / header that is not industry standard (BO:, 2.5x, NR4 ...)
                        found = glossary.entry_at(plain, col)
                        if found:
                            title, text, span = found
                            tip = {"key": (title, row, span[0]), "lines": [title] + wrap_tooltip(text), "x": x + 1, "y": y + 1}
                        else:   # a coloured table cell (a symbol in red / white ...): say what the colour means
                            shade = glossary.color_entry(visible, row, col)
                            if shade:
                                tip = {"key": (shade[0], row, col), "lines": [shade[0]] + wrap_tooltip(shade[1]), "x": x + 1, "y": y + 1}
        except Exception:
            tip = None
        self._set_tooltip(tip)

    def _drag_to(self, x, y):
        m = self._geometry()
        self._freeze(m)
        size = self._console.size if self._console else None
        width = size.width if size else 160
        if self._drag == "v1":
            self.cmd_w_user = x
            self._cmd_manual = True
        elif self._drag == "v2":
            rest = width - m["cmd_w"]
            self.main_frac = min(0.85, max(0.15, (x - m["cmd_w"]) / max(1, rest)))
            self.main_user_sized = True
            self.main_w_user = None
            self.cmd_w_user = self.cmd_w_user or m["cmd_w"]
        elif self._drag == "h":
            self.top_h_user = y - 3
            self._cmd_manual = True
        self._geom = None

    def _hold_key(self, key):
        if key in ("ENTER", "ESC", "CHAR:q", "CHAR:Q"):
            self._hold_event.set()
        else:
            self._scroll_for(self.focus).handle_key(self._alias(key))

    def _menu_key(self, key):
        m = self.menu
        st = self.scroll["cmd"]
        if key == "UP":
            m.move(-1)
        elif key == "DOWN":
            m.move(1)
        elif key == "HOME":
            m.home()
        elif key == "END":
            m.end()
        elif key == "ENTER":
            self._answers.put(m.result())
        elif key in ("LEFT", "RIGHT") and len(m.items) <= 3:
            m.move(-1 if key == "LEFT" else 1)   # Yes/No style choices: left/right pick
        elif key in ("LEFT", "RIGHT"):
            st.scroll_h(-8 if key == "LEFT" else 8)
        elif key in ("PGUP", "PGDN"):
            m.turn_page(-1 if key == "PGUP" else 1)   # the options come four at a time: PgUp/PgDn = another page
        elif key == "BACKSPACE":
            m.backspace()
        elif key == "ESC":
            m.clear_buffer()
        elif key.startswith("CHAR:"):
            m.type_char(key[5:])

    def _text_key(self, key):
        t = self.text
        st = self.scroll["cmd"]
        if t.confirm:
            if not st.handle_key(key):
                self._answers.put("")
            return
        if key == "ENTER":
            self._answers.put(t.buffer)
        elif key in ("LEFT", "RIGHT"):
            st.scroll_h(-8 if key == "LEFT" else 8)
        elif key in ("PGUP", "PGDN"):
            st.page(-1 if key == "PGUP" else 1)
        elif key == "BACKSPACE":
            t.buffer = t.buffer[:-1]
        elif key == "ESC":
            t.buffer = ""
        elif key.startswith("CHAR:"):
            t.buffer += key[5:]

    def _busy_key(self, key):
        actions = [a[0] for a in self.busy_actions()]
        if key == "UP":
            self.busy_index = (self.busy_index - 1) % len(actions)
        elif key == "DOWN":
            self.busy_index = (self.busy_index + 1) % len(actions)
        elif key == "ENTER":
            self._run_action(actions[self.busy_index])
        elif key in ("PGUP", "PGDN", "HOME", "END", "LEFT", "RIGHT"):
            self.scroll["cmd"].handle_key(key)      # scroll the static command text
        elif key.startswith("CHAR:"):
            if key[5:].upper() == "N":
                self.walk.advance()             # next tip of the walkthrough
            else:
                self._run_action(key[5:].upper())

    def _run_action(self, action):
        if action == "P":
            if (self.activity or "scan") != "scan":
                return
            if self.paused:
                process_control.resume_children()
            else:
                process_control.pause_children()
            self.paused = not self.paused
        elif action == "S":
            self._interrupted = True
            self.paused = False
            self.on_stop()
        elif action == "D":
            self.set_side_visible(not self.side_visible)
        elif action == "L":
            self.side_mode = "jit" if self.side_mode == "logs" else "logs"
            if not self.side_visible:
                self.set_side_visible(True)
        elif action == "TAB":
            self._cycle_focus(1)
        elif action == "F5":
            self.show_help = True

    # ------------------------------------------------------------- rendering
    SETTLE = 0.06      # wait for writers to go quiet (scan redraws erase+reprint tables)
    MAX_STALE = 0.30   # ...but never leave the screen older than this

    def mark_dirty(self):
        self._last_write = time.monotonic()
        self._dirty.set()

    def _render_loop(self):
        last_draw = 0.0
        while self._running:
            self._dirty.wait(0.25)
            if self._suspended:
                continue
            now = time.monotonic()
            animate = self.mode == "busy" and now - last_draw > 0.25
            if not (self._dirty.is_set() or animate):
                continue
            # Debounce: a scan prints a table then erases + reprints it on every tick. Drawing
            # in the middle of that shows half-erased frames (flicker); wait for a quiet moment.
            first = now
            while (time.monotonic() - self._last_write < self.SETTLE
                   and time.monotonic() - first < self.MAX_STALE and self._running):
                time.sleep(0.01)
            self._dirty.clear()
            self._draw()
            last_draw = time.monotonic()
            time.sleep(0.03)  # cap at ~25 fps worst case

    def _draw(self):
        try:
            out = self._out or self._orig_stdout
            self._sync_pty_size()
            out.write("\x1b[?2026h")  # synchronized output: terminal paints the frame atomically
            self._live.update(self.render(), refresh=True)
            out.write("\x1b[?2026l")
            out.flush()
        except Exception:
            pass

    def metrics(self, width, height):
        """Geometry of the windows for a terminal of ``width`` x ``height``.

        The command window is wide while it asks something and shrinks to a strip while a scan
        runs; the user can override every boundary with the keyboard or the mouse.
        """
        body = height - 3 - 1                       # minus header and footer
        if self.mode != self._sized_mode:           # a new screen (question, scan, results) sizes the windows again
            self._cmd_manual = False
            self._sized_mode = self.mode
        auto = self.mode in ("menu", "text") and not self._cmd_manual   # a question after the results too
        top_h = None if auto else self.top_h_user
        if top_h is None and self.results_mode and not auto:
            # results get the screen: the banner window is just the banner (art, UPI id, NSE/BSE status,
            # version line) plus its two borders, never shorter than the QR code beside it
            top_h = (self.banner_rows or (10 if self.show_banner else 4)) + 2 + (2 if self.monitor_mode else 0)   # monitor: 2 progress lines
            if self.qr_fits() and body >= self.QR_MIN_BODY:
                top_h = max(top_h, upiqr.size()[1] + 2)
        cmd_w = self.cmd_w_user
        if self.focus == "cmd" and self.mode == "menu" and self.menu is not None and not self._cmd_manual:
            # Focused Command window on a menu: it grows to show every option in full (no wrapping, no cap)
            cmd_w = max(22, self._input_cols())
            top_h = self._input_rows(cmd_w - 4)
        elif auto:
            # Input window: just wide and tall enough for the question and its options, never more than half
            # the width or 40% of the height. Options that do not fit the width wrap; a longer menu scrolls.
            cmd_w = min(max(22, self._input_cols()), max(22, int(width * 0.50)))
            cap = max(6, int(height * 0.40))
            top_h = min(self._input_rows(cmd_w - 4), cap)
            if self.qr_fits() and body >= self.QR_MIN_BODY:
                top_h = max(top_h, min(upiqr.size()[1] + 2, cap))
        elif top_h is None:
            top_h = max(6, int(height * 0.30))               # Input window (and its neighbours): 30% of the height
            if self.qr_fits() and body >= self.QR_MIN_BODY:
                top_h = max(top_h, upiqr.size()[1] + 2)
        top_h = min(max(6, top_h), max(6, body - 6))
        if self.focus == "final" and not self._cmd_manual:
            top_h = 4                                       # Final focused: Command/Input shrinks to two lines of text
        final_h = body - top_h
        if not auto:
            if cmd_w is None:
                if self.mode in ("busy", "hold"):
                    cmd_w = 30
                else:                                       # wide enough for every menu option, at most half the width
                    cmd_w = max(self._menu_cols() + 4, int(width * 0.50))
        cmd_w = min(max(22, cmd_w), max(22, width - 44))
        rest = width - cmd_w
        if not self.side_shown():
            main_w = rest                                   # no Debug/Live window: its room goes to the banner/progress
        elif self.main_w_user:
            main_w = self.main_w_user + self._info_cols()   # the banner, the QR and the text block beside it
        else:
            main_w = int(rest * self.main_frac)
        main_w = rest if not self.side_shown() else min(max(20, main_w), rest - 20)
        return {"top_h": top_h, "final_h": final_h, "cmd_w": cmd_w, "main_w": main_w, "side_w": rest - main_w,
                "final_cols": max(20, width - 4), "final_rows": max(5, final_h - 2)}

    def _input_cols(self):
        """Outer width the Command window needs for the question on screen (the menu's longest option, or the prompt)."""
        if self.mode == "menu" and self.menu is not None:
            title = len(strip_ansi(getattr(self.menu, "title", "") or "").strip())
            return max(self._menu_cols() + 4, title + 4)       # the hint lines wrap, so they do not set the width
        prompt = len(strip_ansi(self.text.prompt).strip()) if self.text is not None else 0
        return prompt + 4

    def _input_rows(self, inner_w):
        """Rows (border included) the Command window needs to show the whole question at ``inner_w`` columns."""
        if self.mode == "menu" and self.menu is not None:
            return panels.menu_rows_needed(self.menu, inner_w) + 2
        return 7                                           # prompt, input line, hints, and a line of the text above

    def _menu_cols(self):
        """Columns the option list of the menu on screen needs (0 when there is none)."""
        menu = self.menu if self.mode == "menu" else None
        if menu is None or not menu.items:
            return 0
        keyw = max(len(i.key) for i in menu.items)
        return max(keyw + len(i.label) + 7 for i in menu.items)

    def _info_cols(self):
        """Columns the UPI/user/plan/alerts text block needs beside the QR code (0 without a QR)."""
        if not self.qr_fits():
            return 0
        _, width = userinfo.render_rows(self.userinfo.snapshot())
        return width + 1

    def _sync_pty_size(self):
        """Tell libraries (progress bars, tabulate) the width they really have: the final window."""
        if self._fdcap is None or not self._console:
            return
        size = self._console.size
        m = self.metrics(size.width, size.height)
        dims = (m["final_rows"], m["final_cols"])
        if dims != getattr(self, "_pty_size", None):
            self._pty_size = dims
            self._fdcap.set_size(*dims)

    def _final_layout_seen(self, visible, hscroll):
        self._final_visible, self._final_hscroll = visible, hscroll
        self._seen["final"] = (visible, hscroll)

    def _panel(self, content, title, name, subtitle=""):
        focused = self.focus == name
        return Panel(content, title=title, subtitle=subtitle or None,
                     border_style="bright_cyan" if focused else "grey42",
                     title_align="left", subtitle_align="right", padding=(0, 1))

    def render(self):
        root = self._render_root()
        self._walk_overlay = None
        if self.tooltip and not self.show_help:
            root = Overlay(root, self.tooltip["lines"], self.tooltip["x"], self.tooltip["y"])
        elif not self.show_help and not self.monitor_mode and self._geom:
            tip = self.walk.tip()
            if tip:
                m = self._geom
                where = tip["draw_at"]
                x = m["cmd_w"] + 2 if where == "main" else 2
                y = m["top_h"] + 5 if where == "final" else 5
                root = Overlay(root, tip["lines"], x, y, style=walkthrough_style)
                self._walk_overlay = root
        return theme.Themed(root, self.bg_rgb)

    def _render_root(self):
        size = self._console.size if self._console else None
        width, height = (size.width, size.height) if size else (160, 48)
        if self.show_help:
            return render_help()
        if self.monitor_mode and self.dashboard_text and not any(l.strip() for l in self.final.snapshot()):
            self.final.set_text(self.dashboard_text)       # the dashboard is never left empty by stray output
        m = self.metrics(width, height)
        self._geom = m
        root = Layout()
        root.split_column(Layout(name="header", size=3), Layout(name="top", size=m["top_h"]),
                          Layout(name="final"), Layout(name="footer", size=1))
        header = Text()
        header.append(" PKScreener ", style="bold black on cyan")
        from pkscreener.classes import VERSION
        info = userinfo.one_line(self.userinfo.snapshot())
        header.append(f"  v{VERSION}", style="bold white")
        if info:
            header.append(f" · {info}", style="bold green")
        header.append("   F5/? help", style="cyan")
        header.append(f"   {self.status}" if self.status else "", style="grey62")
        header.append("   ⏸ PAUSED" if self.paused else "", style="bold yellow")
        root["header"].update(Panel(header, border_style="grey42", padding=(0, 0)))

        top = root["top"]
        if not self.side_shown():
            top.split_row(Layout(name="cmd", size=m["cmd_w"]), Layout(name="main"))
        else:
            top.split_row(Layout(name="cmd", size=m["cmd_w"]), Layout(name="main", size=m["main_w"]), Layout(name="side"))
        title = {"menu": "Command", "text": "Input", "keypress": "Time Travel", "hold": "Finished"}.get(self.mode, "Controls")
        top["cmd"].update(self._panel(CommandView(self), f"[b]{title}[/b] [grey62]F1[/]", "cmd",
                                      self.scroll["cmd"].describe() if self.mode in ("menu", "text") else ""))
        main_view = ScrollView(self.main, self.scroll["main"],
                               lambda ls: main_pins(ls, self.banner_text),
                               min_body=0 if (self.results_mode and not self.monitor_mode) else 2,
                               on_layout=lambda v, h: self._seen.__setitem__("main", (v, h)))
        qr_w, qr_h = upiqr.size()
        main_title = "[b]Progress[/b] [grey62]F2[/]"
        if self.qr_fits() and m["main_w"] - 4 >= qr_w + 1 + 24 and m["top_h"] - 2 >= qr_h:
            info, info_w = userinfo.render_rows(self.userinfo.snapshot())
            if m["main_w"] - 4 < qr_w + 1 + 12 + info_w + 1:          # too narrow for the text block: QR only
                info, info_w = [], 0
            main_view = WithSideImage(main_view, upiqr.render_rows(), qr_w, info_rows=info, info_width=info_w)
        if not isinstance(main_view, WithSideImage):
            pass    # version, login, plan and alerts balance are in the header line at the top
        if self.chart is not None:                              # a chosen result row: its chart replaces Progress
            top["main"].update(self._panel(chart_view.ChartView(self.chart),
                                           f"[b]Chart[/b] [grey62]{self.chart.symbol}  F2[/]", "main",
                                           self.chart.live_label()))
        else:
            top["main"].update(self._panel(main_view, main_title, "main", self.scroll["main"].describe()))
        side = self.side_name()
        side_title = ("Debug Logs" if side == "logs"
                      else f"Live Results ({self.jit_count} found)")
        if self.side_shown():
            top["side"].update(self._panel(ScrollView(getattr(self, side), self.scroll[side],
                                                      jit_pins if side == "jit" else None,
                                                      on_layout=lambda v, h: self._seen.__setitem__("side", (v, h))),
                                           f"[b]{side_title}[/b] [grey62]F3[/]", "side", self.scroll[side].describe()))
        final_title = ("Market Monitor  (live + final results)" if self.monitor_mode
                       else "Final Results")
        root["final"].update(self._panel(ScrollView(self.final, self.scroll["final"],
                                         (lambda ls: [[]]) if self.monitor_mode else final_pins,
                                         blink=self.blink_state, on_layout=self._final_layout_seen,
                                         decorate=self._final_decorate),
                                         f"[b]{final_title}[/b] [grey62]F4[/] [grey62]UPI: PKScreener@APL[/]", "final",
                                         self.scroll["final"].describe() + ("  ·  ↑↓ row, Enter: chart" if self.results_mode and not self.monitor_mode else "")))
        root["footer"].update(Text(self._hints(), style="grey62", no_wrap=True, overflow="ellipsis"))
        return root

    def _hints(self):
        if self.mode == "hold":
            return (" scroll: wheel / ↑↓←→ / PgUp PgDn Home End / j k h l g G Ctrl+U Ctrl+D   "
                    "resize: drag borders or Shift+arrows   Tab/F1-F4 window   Enter/Q exit")
        if self.focus != "cmd":
            return (f" scroll {self.focus}: wheel / ↑↓←→ / j k h l / g G / Ctrl+U Ctrl+D   "
                    "resize: Shift+arrows or < > + -   Esc: commands   Ctrl+L: logs/live")
        return (" Tab / F1-F4 or click: focus window   Shift+arrows: resize   wheel: scroll   "
                "Ctrl+L: logs ⇄ live   F5/?: all keys   Ctrl+C: stop/exit")


# --------------------------------------------------------------- singleton API
_ui = None


def get_ui():
    return _ui


def set_ui(ui):
    global _ui
    _ui = ui


def is_active():
    return _ui is not None and _ui.active


def start(logs_enabled=False, **kw):
    """Create + start the UI; returns the instance or None if the terminal can't host it."""
    ui = PKTui(logs_enabled=logs_enabled, **kw)
    if not ui.start():
        return None
    set_ui(ui)
    return ui
