"""
Windows console support for the multi-window UI (the default on Windows; ``--classic`` or
``PKSCREENER_WINDOWS_TUI=0`` selects the classic console).

Everything here is a no-op off Windows, and every ctypes call is wrapped so a missing or
refused console API makes the caller fall back to the classic console instead of crashing.

Opt out with ``PKSCREENER_WINDOWS_TUI=0`` (or ``--classic`` on the command line).
Check a machine first with ``python -m pkscreener.classes.tui.wincheck``.
"""
import os

ENV_SWITCH = "PKSCREENER_WINDOWS_TUI"

STD_INPUT_HANDLE = -10
STD_OUTPUT_HANDLE = -11
STD_ERROR_HANDLE = -12

ENABLE_PROCESSED_INPUT = 0x0001
ENABLE_QUICK_EDIT_MODE = 0x0040
ENABLE_EXTENDED_FLAGS = 0x0080
ENABLE_MOUSE_INPUT = 0x0010
ENABLE_VIRTUAL_TERMINAL_INPUT = 0x0200
ENABLE_PROCESSED_OUTPUT = 0x0001
ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
CP_UTF8 = 65001


def is_windows():
    return os.name == "nt"


def opted_in(environ=None):
    """True when the user explicitly asked for the multi-window UI on Windows."""
    environ = os.environ if environ is None else environ
    return str(environ.get(ENV_SWITCH, "")).strip().lower() in ("1", "true", "yes", "on")


def opted_out(environ=None):
    """True when the user explicitly asked for the classic console on Windows (the multi-window UI is the default)."""
    environ = os.environ if environ is None else environ
    return str(environ.get(ENV_SWITCH, "")).strip().lower() in ("0", "false", "no", "off")


def _kernel32():  # pragma: no cover - windows only
    import ctypes
    return ctypes.WinDLL("kernel32", use_last_error=True)


def _get_mode(k32, handle):  # pragma: no cover - windows only
    import ctypes
    from ctypes import wintypes
    mode = wintypes.DWORD()
    if not k32.GetConsoleMode(handle, ctypes.byref(mode)):
        return None
    return mode.value


def enable_vt():  # pragma: no cover - windows only
    """
    Turn on ANSI output processing and ANSI keyboard/mouse input, switch the output code page
    to UTF-8 and disable QuickEdit (it swallows mouse events).

    Returns ``(ok, state)``; pass ``state`` to :func:`restore_console`. ``ok`` is False when the
    console cannot render ANSI (very old conhost, redirected handles) -> use the classic console.
    """
    if not is_windows():
        return False, None
    try:
        k32 = _kernel32()
        k32.GetStdHandle.restype = __import__("ctypes").c_void_p
        hin = k32.GetStdHandle(STD_INPUT_HANDLE)
        hout = k32.GetStdHandle(STD_OUTPUT_HANDLE)
        old_in, old_out = _get_mode(k32, hin), _get_mode(k32, hout)
        if old_in is None or old_out is None:
            return False, None
        state = {"in": old_in, "out": old_out, "cp": k32.GetConsoleOutputCP(), "hin": hin, "hout": hout}
        if not k32.SetConsoleMode(hout, old_out | ENABLE_PROCESSED_OUTPUT | ENABLE_VIRTUAL_TERMINAL_PROCESSING):
            return False, None
        new_in = (old_in | ENABLE_VIRTUAL_TERMINAL_INPUT | ENABLE_EXTENDED_FLAGS | ENABLE_MOUSE_INPUT) & ~ENABLE_QUICK_EDIT_MODE
        state["vt_in"] = bool(k32.SetConsoleMode(hin, new_in))   # False: keys fall back to msvcrt codes
        k32.SetConsoleOutputCP(CP_UTF8)
        return True, state
    except Exception:
        return False, None


def restore_console(state):  # pragma: no cover - windows only
    if not state or not is_windows():
        return
    try:
        k32 = _kernel32()
        k32.SetConsoleMode(state["hin"], state["in"])
        k32.SetConsoleMode(state["hout"], state["out"])
        k32.SetConsoleOutputCP(state["cp"])
    except Exception:
        pass


def os_handle(fd):  # pragma: no cover - windows only
    import msvcrt
    return msvcrt.get_osfhandle(fd)


def set_std_handle(which, fd):  # pragma: no cover - windows only
    """Point the process' STD_*_HANDLE at CRT descriptor ``fd`` (child processes inherit it)."""
    try:
        import ctypes
        k32 = _kernel32()
        k32.SetStdHandle.argtypes = [ctypes.c_ulong, ctypes.c_void_p]
        return bool(k32.SetStdHandle(which & 0xFFFFFFFF, os_handle(fd)))
    except Exception:
        return False


def pipe_bytes_available(fd):  # pragma: no cover - windows only
    """Non-blocking 'is there anything to read' for a pipe fd (``select`` only works on sockets here)."""
    import ctypes
    from ctypes import wintypes
    k32 = _kernel32()
    avail = wintypes.DWORD()
    k32.PeekNamedPipe.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                  ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    ok = k32.PeekNamedPipe(os_handle(fd), None, 0, None, ctypes.byref(avail), None)
    if not ok:
        raise OSError("pipe closed")
    return avail.value


def suspend_process(pid):  # pragma: no cover - windows only
    return _nt_process_call("NtSuspendProcess", pid)


def resume_process(pid):  # pragma: no cover - windows only
    return _nt_process_call("NtResumeProcess", pid)


def _nt_process_call(name, pid):  # pragma: no cover - windows only
    import ctypes
    PROCESS_SUSPEND_RESUME = 0x0800
    k32 = _kernel32()
    k32.OpenProcess.restype = ctypes.c_void_p
    handle = k32.OpenProcess(PROCESS_SUSPEND_RESUME, False, int(pid))
    if not handle:
        return False
    try:
        fn = getattr(ctypes.WinDLL("ntdll"), name)
        fn.argtypes = [ctypes.c_void_p]
        return fn(handle) == 0
    finally:
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle(handle)
