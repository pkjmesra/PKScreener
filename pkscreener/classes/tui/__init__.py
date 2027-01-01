"""Multi-window (Command | Banner+Progress | Logs-or-Live | Final results) terminal UI.

The helpers below are what application code calls; they are all no-ops when the UI is not
active, so call sites need no ``if``.
"""
from contextlib import contextmanager

from pkscreener.classes.tui import winconsole  # noqa: F401
from pkscreener.classes.tui.app import PKTui, get_ui, is_active, set_ui, start  # noqa: F401


def phase(name):
    """Route the following output: 'command' (default), 'scan' (progress) or 'final' (results)."""
    ui = get_ui()
    if ui is not None and ui.active:
        ui.emit("phase", name)


@contextmanager
def channel(name):
    """Send the output of the ``with`` block to a specific window ('main', 'cmd', 'final')."""
    ui = get_ui()
    active = ui is not None and ui.active
    if active:
        ui.emit("ch", name)
    try:
        yield
    finally:
        if active:
            ui.emit("ch", "")


def clear(name):
    """Clear a window (in order with the output printed before it)."""
    ui = get_ui()
    if ui is not None and ui.active:
        ui.emit("clear", name)


def bell():
    """One terminal bell on the real terminal. False when the multi-window UI is not running."""
    ui = get_ui()
    return bool(ui is not None and ui.active and ui.bell())


def show_dashboard(text, span=None, blink=0):
    """Market monitor: put the finished dashboard into the Final window in one step. Returns False when the
    multi-window UI is not in monitor mode (the caller then prints it to the console)."""
    ui = get_ui()
    if ui is None or not ui.active or not getattr(ui, "monitor_mode", False):
        return False
    ui.set_dashboard(text, span=span, blink=blink)
    return True


def set_monitor_mode(live_hook=None, prompt_hook=None, stages_hook=None):
    """Market monitor (-m): live results and final results merge into the Final window, which holds the
    dashboard; the Live Results window is not shown. ``live_hook(rows)`` repaints it while a scan runs;
    ``prompt_hook(prompt)`` answers a question a scan asks (nobody is there to type); ``stages_hook()`` is
    the number of scans chained in the running option (only the last one's stocks are its result)."""
    ui = get_ui()
    if ui is not None and ui.active:
        ui.monitor_mode = True
        ui.monitor_live_hook = live_hook
        ui.monitor_prompt_hook = prompt_hook
        ui.monitor_stages_hook = stages_hook
        ui.results_mode = True
        ui.fit_banner_to_mode()
        ui._geom = None
        ui.mark_dirty()


def clear_monitor_mode():
    """The market monitor ended (the user stopped it from the M menu): the normal windows are back."""
    ui = get_ui()
    if ui is not None and ui.active:
        ui.monitor_mode = False
        ui.monitor_live_hook = ui.monitor_prompt_hook = ui.monitor_stages_hook = None
        ui.results_mode = False
        ui.dashboard_text = ""
        ui._interrupted = False
        ui.paused = False
        ui.fit_banner_to_mode()
        ui._geom = None
        ui.mark_dirty()


def queue_monitor(user_args):
    """With the multi-window UI active: have the CLI loop run the market monitor in this process (menu M),
    like ``-m``, instead of a child process whose output no window could route. True when queued."""
    if not is_active() or user_args is None:
        return False
    user_args.pending_monitor = True
    return True


def begin_scan(total=0):
    ui = get_ui()
    if ui is not None and ui.active:
        ui.begin_scan(total)


def begin_final(defer=False):
    ui = get_ui()
    if ui is not None and ui.active:
        ui.begin_final(defer=defer)


@contextmanager
def keep_final_results():
    """Multi-window UI: clear the Final Results window once, then let every scan's result tables (and the
    final summary) of the ``with`` block pile up in it instead of replacing the previous scan's."""
    ui = get_ui()
    if ui is None or not ui.active:
        yield
        return
    ui.emit("clear", "final")
    ui.keep_final = True
    try:
        yield
    finally:
        ui.keep_final = False


@contextmanager
def report(title=""):
    """Informational output (help, configuration, update check ...): shown full width in the Final
    Results window under a title line, exactly where the result tables of a scan go. The prompt that
    follows ("Press <Enter>") stays in the Command window."""
    ui = get_ui()
    if ui is None or not ui.active:
        yield
        return
    ui.begin_report(title)
    with channel("final"):
        if title:
            import sys
            sys.stdout.write(f"\x1b[1;33m  \u258c {title}\x1b[0m\n\n")
            sys.stdout.flush()
        yield


@contextmanager
def results_channel():
    """Result tables: the Final window, or nowhere for a piped step that another step follows."""
    ui = get_ui()
    hidden = ui is not None and ui.active and (getattr(ui, "defer_results", False) or getattr(ui, "monitor_mode", False))
    target = "null" if hidden else "final"      # in monitor mode the dashboard alone owns the Final window
    with channel(target):
        yield


def jit_result(row, n=None):
    ui = get_ui()
    if ui is not None and ui.active:
        ui.jit_result(row, n)


def final_phase(fn):
    """Decorator: everything the function prints is a final result (full-width window)."""
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        begin_final()
        return fn(*a, **kw)
    return wrapper


def in_final():
    """True while result tables are being printed (program order, so race-free)."""
    ui = get_ui()
    return bool(ui is not None and ui.active and getattr(ui, "in_final", False))



def final_channel(fn):
    """Decorator: the function's output is result tables - send it to the Final Results window."""
    from functools import wraps

    @wraps(fn)
    def wrapper(*a, **kw):
        with results_channel():
            return fn(*a, **kw)
    return wrapper


@contextmanager
def progress(activity):
    """Output of the ``with`` block is progress (Banner & Progress window); controls say e.g. "Pause login"."""
    ui = get_ui()
    if ui is None or not ui.active:
        yield
        return
    prev_activity, prev_phase = ui.activity, ui.cur_phase
    ui.activity = activity
    ui.emit("phase", "scan")
    try:
        yield
    finally:
        ui.activity = prev_activity
        ui.emit("phase", prev_phase)
        ui.mark_dirty()


def piped_chain_options(command):
    """The ``-o`` chain (e.g. ``X:12:9:2.5:>|X:0:31:>``) of a piped-scanner command line, or None.

    A predefined/piped scan used to be run by launching a second PKScreener process with the command
    line, whose output the multi-window UI could neither route nor show. Instead the same chain is
    run in this process (see ``queue_piped_scan``) so it gets the usual windows.
    """
    import re
    m = re.search(r"""\s-o\s+(?:"([^"]+)"|'([^']+)'|(\S+))""", " " + str(command or ""))
    if not m:
        return None
    chain = next(g for g in m.groups() if g)
    return chain.strip() or None


def predefined_progress_status(chain):
    """``  [+] P_1_<scan>_<index> => Running ...`` when ``chain`` is one of the predefined scans, else None.

    The child-process launch carried this label (``--systemlaunched``), so the result summary said
    "You chose: P_1_1_12". Run in-process, the chain has no label and the summary would name only its last
    step (X_0_27); this restores it.
    """
    import re
    try:
        from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_VALUES
        parts = str(chain).split(":")
        if len(parts) < 2 or not parts[1].isnumeric():
            return None
        index = parts[1]
        wanted = re.sub(r"^X:\d+:", "X:12:", str(chain), count=1)
        for position, value in enumerate(PREDEFINED_SCAN_MENU_VALUES, start=1):
            quoted = re.search(r"'([^']+)'", value)
            if quoted and quoted.group(1) == wanted:
                code = f"P_1_{position}_{index}"
                return f"  [+] {code} => Running {code}"
    except Exception:
        pass
    return None


def queue_piped_scan(user_args, command):
    """With the multi-window UI active: queue the command's chain for the CLI loop to run in-process.

    Returns True when queued (the caller must then not launch a child process).
    """
    if not is_active() or user_args is None:
        return False
    chain = piped_chain_options(command)
    if chain is None:
        return False
    user_args.pending_piped = chain
    status = predefined_progress_status(chain)
    if status:
        user_args.progressstatus = status
    return True


def queue_download(user_args, intraday=False, restore=None):
    """With the multi-window UI active: run the data download (menu D) in this process, in the usual
    windows (progress in Banner & Progress, outcome in the Final window), instead of a child process whose
    output no window could show. The CLI loop runs it like a scan; ``restore`` runs afterwards, and the
    download flags are put back so the next menu choice is a normal one. Returns True when queued."""
    if not is_active() or user_args is None:
        return False
    saved = (user_args.download, user_args.intraday)

    def after():
        user_args.download, user_args.intraday = saved
        if restore:
            restore()

    user_args.download = True
    if intraday:
        user_args.intraday = "1m"
    user_args.pending_piped = "X:12:0"
    user_args.pending_after = after
    return True


def enable_logs(setup=None):
    """With the multi-window UI active: switch debug logging on in this process and show it in the side
    window (menu L), instead of restarting PKScreener with ``-l``. Returns True when done."""
    ui = get_ui()
    if ui is None or not ui.active:
        return False
    import os
    os.environ["PK_DEBUG_ALL"] = "1"
    os.environ["PK_LOG_LEVEL"] = "10"
    if setup is None:
        from pkscreener.pkscreenercli import LoggerSetup
        setup = LoggerSetup.setup
    setup(should_log=True, trace=False)
    ui.logs_enabled = True
    ui.side_mode = "logs"
    ui.set_side_visible(True)       # the user asked for it from the menu: show the window and remember that
    ui.mark_dirty()
    return True


def activate_logging(setup=None):
    """Switch debug logging on in this process without announcing it (the Debug Logs window shows it).
    Called when the user first asks for that window; until then nothing is logged."""
    import os
    os.environ["PK_DEBUG_ALL"] = "1"
    os.environ["PK_LOG_LEVEL"] = "10"
    if setup is None:
        from pkscreener.pkscreenercli import LoggerSetup
        setup = LoggerSetup.setup
    setup(should_log=True, trace=False, quiet=True)
    return True


def run_in_windows(command, title="", activity="monitor"):
    """With the multi-window UI active: run ``command`` inside the windows (see ``PKTui.run_in_windows``).
    Returns its exit status, or None when the UI is not active (the caller then runs it classically)."""
    ui = get_ui()
    if ui is None or not ui.active:
        return None
    return ui.run_in_windows(command, title, activity)


def restart_walkthrough():
    """Help menu: walk through the tips again, as on the very first launch. True when the UI shows them."""
    ui = get_ui()
    if ui is None or not ui.active:
        return False
    ui.walk.restart()
    ui.mark_dirty()
    return True
