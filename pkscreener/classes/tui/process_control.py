"""Pause / resume / stop of a running scan (worker processes) from the TUI."""
import os
import signal
import threading

from pkscreener.classes.tui import winconsole


def _child_pids():
    try:
        import psutil
        return [p.pid for p in psutil.Process().children(recursive=True)]
    except Exception:
        import multiprocessing
        return [p.pid for p in multiprocessing.active_children() if p.pid]


def _windows_each(action, pids):
    """Suspend/resume workers through ntdll (no SIGSTOP on Windows). ``action`` is injected for tests."""
    n = 0
    for pid in (pids if pids is not None else _child_pids()):
        try:
            if action(pid):
                n += 1
        except Exception:
            pass
    return n


def pause_children(kill=os.kill, pids=None, win_suspend=None):
    """SIGSTOP every worker (NtSuspendProcess on Windows). Returns how many were paused."""
    if not hasattr(signal, "SIGSTOP"):
        if not winconsole.is_windows():
            return 0
        return _windows_each(win_suspend or winconsole.suspend_process, pids)
    n = 0
    for pid in (pids if pids is not None else _child_pids()):
        try:
            kill(pid, signal.SIGSTOP)
            n += 1
        except Exception:
            pass
    return n


def resume_children(kill=os.kill, pids=None, win_resume=None):
    if not hasattr(signal, "SIGCONT"):
        if not winconsole.is_windows():
            return 0
        return _windows_each(win_resume or winconsole.resume_process, pids)
    n = 0
    for pid in (pids if pids is not None else _child_pids()):
        try:
            kill(pid, signal.SIGCONT)
            n += 1
        except Exception:
            pass
    return n


def stop_scan(killpg=None, kill=os.kill, main_thread_interrupt=None):
    """
    Behave exactly like the user pressing Ctrl+C: deliver SIGINT to the whole
    process group (main process + workers), which the scan code already handles
    by setting its keyboard-interrupt event and shutting down gracefully.
    """
    resume_children()  # a stopped worker cannot handle the signal
    if winconsole.is_windows():
        # os.kill(pid, SIGINT) would *terminate* the process on Windows; CTRL_C_EVENT (pid 0 = every
        # process on this console) is what the Ctrl+C key sends, so workers and main thread see it.
        try:
            kill(0, signal.CTRL_C_EVENT)
            return True
        except Exception:
            pass
        try:
            (main_thread_interrupt or __import__("_thread").interrupt_main)()
            return True
        except Exception:
            return False
    try:
        if hasattr(os, "killpg") and hasattr(os, "getpgrp"):
            (killpg or os.killpg)(os.getpgrp(), signal.SIGINT)
            return True
        kill(os.getpid(), signal.SIGINT)
        return True
    except Exception:
        try:
            (main_thread_interrupt or __import__("_thread").interrupt_main)()
            return True
        except Exception:
            return False
