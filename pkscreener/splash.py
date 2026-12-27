"""
Start-up splash, shown while the program is launching but not yet ready.

Heavy imports (pandas, numpy, numba ...) and, for a one-file binary, unpacking itself, make the first seconds
look dead. Two layers cover them, on every supported platform:

* **Native window** (Windows and Linux one-file binaries): PyInstaller's bootloader shows
  ``screenshots/splash.png`` *before* anything is unpacked (``--splash``, see ``scripts/pyi_splash_args.py``)
  and this module only closes it (``pyi_splash.close()``) once the program is ready. PyInstaller offers no
  such window on macOS.
* **Console banner** (everywhere there is a terminal - macOS, Linux, Windows, ``pip`` installs, and the first
  line the Python code can run in any binary): the logo is printed before the heavy imports start.

Imports nothing heavy on purpose: it must run before everything else. Every function is safe to call any
number of times and never raises. Set ``PKSCREENER_NO_SPLASH=1`` to switch both layers off.
"""
import atexit
import os
import sys
import time

UPI_ID = "PKScreener@APL"
LOGO = (
    "\u2588\u2588\u2588\u2588\u2588\u2588  \u2588\u2588   \u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\u2588  \u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588  \u2588\u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588\u2588    \u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\n"
    "\u2588\u2588   \u2588\u2588 \u2588\u2588  \u2588\u2588  \u2588\u2588      \u2588\u2588      \u2588\u2588   \u2588\u2588 \u2588\u2588      \u2588\u2588      \u2588\u2588\u2588\u2588   \u2588\u2588 \u2588\u2588      \u2588\u2588   \u2588\u2588\n"
    "\u2588\u2588\u2588\u2588\u2588\u2588  \u2588\u2588\u2588\u2588\u2588   \u2588\u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588      \u2588\u2588\u2588\u2588\u2588\u2588  \u2588\u2588\u2588\u2588\u2588   \u2588\u2588\u2588\u2588\u2588   \u2588\u2588 \u2588\u2588  \u2588\u2588 \u2588\u2588\u2588\u2588\u2588   \u2588\u2588\u2588\u2588\u2588\u2588\n"
    "\u2588\u2588      \u2588\u2588  \u2588\u2588       \u2588\u2588 \u2588\u2588      \u2588\u2588   \u2588\u2588 \u2588\u2588      \u2588\u2588      \u2588\u2588  \u2588\u2588 \u2588\u2588 \u2588\u2588      \u2588\u2588   \u2588\u2588\n"
    "\u2588\u2588      \u2588\u2588   \u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\u2588  \u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588   \u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588   \u2588\u2588\u2588\u2588 \u2588\u2588\u2588\u2588\u2588\u2588\u2588 \u2588\u2588   \u2588\u2588"
)
TAGLINE = f"MADE IN INDIA  (UPI: {UPI_ID})"
_shown = False
_closed = False
_started_at = time.time()   # this module is the first thing the program imports
_ready_at = None            # when the splash was taken down = the program was ready


def disabled(environ=None):
    environ = os.environ if environ is None else environ
    return bool(str(environ.get("PKSCREENER_NO_SPLASH", "")).strip().lower() in ("1", "true", "yes", "on"))

def _bannerEnabled() -> bool:
    """The ``showBanner`` config flag (default off). Imported lazily to avoid circular imports."""
    try:
        from pkscreener.classes import ConfigManager
        return bool(getattr(ConfigManager.tools(), "showBanner", False))
    except Exception:
        return False

def _is_main_process():
    """Worker processes of a multiprocessing pool re-run this module: they must stay silent."""
    try:
        import multiprocessing
        return multiprocessing.parent_process() is None
    except Exception:
        return "MainProcess" in str(getattr(sys.modules.get("multiprocessing"), "current_process", lambda: "")())


def _supports_ansi(stream, platform=None, environ=None):
    environ = os.environ if environ is None else environ
    platform = platform or sys.platform
    if environ.get("NO_COLOR"):
        return False
    if platform != "win32":
        return True
    # Windows Terminal, VS Code, ConEmu and modern conhost (VT enabled by us) understand ANSI
    return bool(environ.get("WT_SESSION") or environ.get("ANSICON") or environ.get("ConEmuANSI") == "ON"
                or environ.get("TERM_PROGRAM") or _enable_windows_vt(stream))


def _enable_windows_vt(stream):
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def render(version="", ansi=True):
    """The console splash as text (pure function; also what the tests look at)."""
    if not _bannerEnabled():
        return ""
    green, dim, off = ("\x1b[92m", "\x1b[90m", "\x1b[0m") if ansi else ("", "", "")
    head = f"{green}{LOGO}{off}"
    ver = f"  v{version}" if version else ""
    return (f"\n{head}\n{green}{TAGLINE}{off}{dim}{ver}{off}\n"
            f"{dim}Starting PKScreener ... loading the screener engine, data tools and menus ...{off}\n")


def show(version="", stream=None, environ=None):
    """Print the logo banner now (once), only to an interactive terminal of the main process."""
    global _shown
    try:
        stream = stream or sys.stdout
        if _shown or disabled(environ) or not _is_main_process():
            return False
        if not (stream is not None and stream.isatty()):
            return False
        env = os.environ if environ is None else environ
        if "RUNNER" in env:
            return False
        stream.write(render(version, ansi=_supports_ansi(stream, environ=environ)))
        stream.flush()
        _shown = True
        return True
    except Exception:
        return False


def _native_splash_available(environ=None):
    """``pyi_splash`` prints a traceback *itself* (it does not raise) when imported without the bootloader's
    ``_PYI_SPLASH_IPC`` variable - e.g. in multiprocessing/TUI child processes of a one-file binary. So the
    import must be guarded by this check; a surrounding ``try/except`` cannot silence it."""
    env = os.environ if environ is None else environ
    return bool(env.get("_PYI_SPLASH_IPC"))


def info(environ=None):
    """What the launch looked like (for the usage analytics): was a splash shown, and how long did start-up take."""
    return {"console_splash": bool(_shown), "native_splash": _native_splash_available(environ),
            "disabled": disabled(environ), "startup_secs": round((_ready_at or time.time()) - _started_at, 2),
            "started_at": _started_at}


def update_text(text):
    """Status text on the native splash (no-op unless the binary was built with a text-capable splash)."""
    try:
        if not _native_splash_available():
            return
        import pyi_splash  # only exists inside a PyInstaller binary built with --splash
        pyi_splash.update_text(text)
    except Exception:
        pass


def close():
    """The program is ready: remove the native splash window. Safe to call any number of times."""
    global _closed, _ready_at
    if _closed:
        return False
    _closed = True
    _ready_at = time.time()
    try:
        if not _native_splash_available():
            return False
        import pyi_splash
        pyi_splash.close()
        return True
    except Exception:
        return False


atexit.register(close)   # an early exit or crash must not leave the splash window hanging around
