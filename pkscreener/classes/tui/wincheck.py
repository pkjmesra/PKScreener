"""
Self-check for running the multi-window UI on a Windows machine / VM.

    python -m pkscreener.classes.tui.wincheck            # automatic checks + interactive key test
    python -m pkscreener.classes.tui.wincheck --no-keys  # automatic checks only

Prints PASS / FAIL / SKIP per check and exits non-zero on any FAIL, so the output can be pasted
into a bug report. Nothing is written to disk. The checks also run (with the pipe capture mode)
on macOS/Linux, which is how the logic itself is unit-tested.
"""
import os
import subprocess
import sys
import threading
import time

RESULTS = []


def _report(name, status, detail=""):
    RESULTS.append((name, status))
    print(f"  [{status}] {name}" + (f" - {detail}" if detail else ""), flush=True)


def check_environment():
    import platform
    from pkscreener.classes.tui import winconsole
    import shutil
    size = shutil.get_terminal_size()
    term = os.environ.get("WT_SESSION") and "Windows Terminal" or os.environ.get("TERM_PROGRAM") or "unknown/conhost"
    _report("environment", "PASS",
            f"{platform.platform()}, Python {platform.python_version()}, terminal={term}, "
            f"size={size.columns}x{size.lines}, tty={sys.stdin.isatty() and sys.stdout.isatty()}, "
            f"env {winconsole.ENV_SWITCH}={'0 (classic console requested)' if winconsole.opted_out() else 'default (multi-window UI)'}")
    if size.columns < 80 or size.lines < 24:
        _report("terminal size >= 80x24", "FAIL", "enlarge the window; the UI needs at least 80x24")
    else:
        _report("terminal size >= 80x24", "PASS")


def check_console_modes():
    from pkscreener.classes.tui import winconsole
    if os.name != "nt":
        return _report("ANSI console modes", "SKIP", "not Windows")
    ok, state = winconsole.enable_vt()
    if not ok:
        return _report("ANSI console modes", "FAIL",
                       "cannot enable ANSI output (use Windows Terminal, or Windows 10 1809+ conhost)")
    try:
        _report("ANSI output processing", "PASS")
        _report("ANSI keyboard/mouse input", "PASS" if state.get("vt_in") else "FAIL",
                "" if state.get("vt_in") else "arrows still work through the legacy key codes; mouse will not")
    finally:
        winconsole.restore_console(state)


def check_capture(mode=None):
    """fd 1/2 -> pipes: Python print, raw fd write, child process and stderr must all arrive in order."""
    from pkscreener.classes.tui.fdcapture import FdCapture
    out, err = [], []
    cap = FdCapture(out.append, err.append, mode=mode)
    try:
        cap.start(24, 80)
        sys.__stdout__.write("PYTHON-PRINT\n")
        sys.__stdout__.flush()   # the original stream (pytest swaps sys.stdout)
        os.write(1, b"RAW-FD1\n")
        os.write(2, b"RAW-FD2\n")
        subprocess.run([sys.executable, "-c", "print('CHILD-OUT')"], check=False)
        time.sleep(0.5)
    finally:
        cap.stop()
    text_out, text_err = "".join(out), "".join(err)
    for label, hay, needle in (("python print", text_out, "PYTHON-PRINT"), ("raw fd 1 write", text_out, "RAW-FD1"),
                               ("raw fd 2 write", text_err, "RAW-FD2"), ("child process output", text_out, "CHILD-OUT")):
        _report(f"capture: {label}", "PASS" if needle in hay else "FAIL", "" if needle in hay else f"missing {needle!r}")
    print("  (capture restored; this line is on the real console)", flush=True)


def _ticker():  # runs in a spawned child: print a counter forever
    i = 0
    while True:
        i += 1
        print(i, flush=True)
        time.sleep(0.05)


def check_pause_resume():
    """Suspend a worker process and prove it stops ticking, then resumes."""
    from pkscreener.classes.tui import process_control
    proc = subprocess.Popen([sys.executable, "-c",
                             "import time\nwhile True:\n print(1,flush=True)\n time.sleep(0.05)"],
                            stdout=subprocess.PIPE)
    count = [0]

    def drain():
        for _ in proc.stdout:
            count[0] += 1
    threading.Thread(target=drain, daemon=True).start()
    try:
        deadline = time.time() + 10          # interpreter start-up can be slow on a cold VM
        while count[0] < 3 and time.time() < deadline:
            time.sleep(0.05)
        base = count[0]
        n = process_control.pause_children(pids=[proc.pid])
        time.sleep(0.4)
        frozen_from = count[0]
        time.sleep(0.8)
        paused_ok = n == 1 and count[0] - frozen_from <= 1
        _report("pause worker", "PASS" if paused_ok else "FAIL", f"paused={n}, ticks while paused={count[0] - frozen_from}")
        n = process_control.resume_children(pids=[proc.pid])
        time.sleep(0.8)
        resumed_ok = n == 1 and count[0] - frozen_from > 3 and base > 0
        _report("resume worker", "PASS" if resumed_ok else "FAIL", f"resumed={n}, ticks after resume={count[0] - frozen_from}, before pause={base}")
    finally:
        proc.kill()


def check_keys(read=None, timeout=25):
    """Interactive: press the listed keys; each decoded name is shown. 'q' ends the test."""
    from pkscreener.classes.tui import keys
    wanted = ["UP", "DOWN", "LEFT", "RIGHT", "PGUP", "PGDN", "HOME", "END", "F2"]
    seen = set()
    reader = keys.KeyReader()
    if read is None:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return _report("keys", "SKIP", "no interactive console")
        if not reader.open():
            return _report("keys", "FAIL", "cannot put the console into ANSI input mode")
        read = lambda: reader.read_key(0.2)
    print(f"  Press: {', '.join(wanted)} (Fn+arrows on laptops), also try the mouse wheel and a click; "
          f"'q' finishes (auto-ends in {timeout}s).", flush=True)
    mouse = hover = False
    end = time.time() + timeout
    try:
        while time.time() < end:
            key = read()
            if not key:
                continue
            if key.startswith("MOUSE:"):
                mouse = True
                parts = key.split(":")
                if len(parts) > 2 and parts[1].isdigit() and int(parts[1]) & 32 and int(parts[1]) & 3 == 3:
                    hover = True        # motion with no button held: what scan-code tooltips rely on
            print(f"    key -> {key}", flush=True)
            seen.add(key)
            if key == "CHAR:q":
                break
    finally:
        reader.close()
    missing = [k for k in wanted if k not in seen]
    _report("keys", "PASS" if not missing else "FAIL", "" if not missing else f"not seen: {', '.join(missing)}")
    _report("mouse reports", "PASS" if mouse else "SKIP", "" if mouse else "none seen (wheel/click not tried, or not supported)")
    _report("mouse hover (pointer moves, no button)", "PASS" if hover else ("FAIL" if mouse else "SKIP"),
            "" if hover else "not delivered by this console: tooltips then appear on a click instead" if mouse else "move the pointer over the window while the test runs")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    print("PKScreener multi-window UI - Windows self-check")
    check_environment()
    check_console_modes()
    check_capture()
    check_pause_resume()
    if "--no-keys" not in argv:
        check_keys()
    fails = [n for n, s in RESULTS if s == "FAIL"]
    print()
    print(f"{len(RESULTS)} checks, {len(fails)} failed." + (f" Failed: {', '.join(fails)}" if fails else ""))
    print("Then try the real thing:  python pkscreener\\pkscreenercli.py --tui -a Y -e -o X:12:1")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
