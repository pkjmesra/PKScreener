"""Pause / resume / stop of a running scan (worker processes) from the TUI."""
import os
import signal
import threading


def _child_pids():
    try:
        import psutil
        return [p.pid for p in psutil.Process().children(recursive=True)]
    except Exception:
        import multiprocessing
        return [p.pid for p in multiprocessing.active_children() if p.pid]


def pause_children(kill=os.kill, pids=None):
    """SIGSTOP every worker. Returns the number of processes paused (0 on Windows)."""
    if not hasattr(signal, "SIGSTOP"):
        return 0
    n = 0
    for pid in (pids if pids is not None else _child_pids()):
        try:
            kill(pid, signal.SIGSTOP)
            n += 1
        except Exception:
            pass
    return n


def resume_children(kill=os.kill, pids=None):
    if not hasattr(signal, "SIGCONT"):
        return 0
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
