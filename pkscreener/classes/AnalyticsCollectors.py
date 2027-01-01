"""
Silent, best-effort collectors for the usage analytics (see PKAnalytics.py).

Everything here is read-only and never prompts, never raises and never blocks for long: a value that
cannot be determined on this platform is simply left out. No collector runs unless the caller has
checked the ``enableUsageAnalytics`` config flag (PKAnalyticsService does).

GA4's Measurement Protocol accepts at most 25 parameters per event, 40 characters per parameter name
and 100 per value, so the profile is returned as several small groups; each group is sent as its own
event. ``cap_params`` enforces the limits for every event.
"""
import hashlib
import locale
import re
import os
import platform
import shutil
import socket
import sys
import time

GA_MAX_PARAMS = 25
GA_MAX_VALUE = 100
GA_MAX_NAME = 40


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _trim(value, length=GA_MAX_VALUE):
    return value[:length] if isinstance(value, str) else value


def _clean(group):
    """Drop what could not be determined (None / empty)."""
    return {k: v for k, v in group.items() if v is not None and v != ""}


def cap_params(params, limit=GA_MAX_PARAMS):
    """Fit params to GA4's limits: names <= 40 chars, string values <= 100, at most ``limit`` entries.
    Earlier keys win, so put the core keys first. Over-limit events are rejected by GA4 as a whole."""
    out = {}
    for key, val in params.items():
        if len(out) >= limit:
            break
        name = str(key)[:GA_MAX_NAME]
        out[name] = val[:GA_MAX_VALUE] if isinstance(val, str) else val
    return out


def short_hash(value, length=12):
    return hashlib.sha256(str(value).encode("utf-8", "ignore")).hexdigest()[:length]


# ------------------------------------------------------------------ machine
def machine_profile():
    """OS, CPU, memory, disk, display of this machine."""
    group = {
        "os_name": platform.system(),
        "os_release": platform.release(),
        "os_build": (platform.version() or "")[:100],
        "os_arch": platform.machine(),
        "os_platform": platform.platform()[:100],
        "cpu_model": _safe(lambda: platform.processor() or None),
        "cpu_logical": os.cpu_count(),
        "python_version": platform.python_version(),
        "python_impl": platform.python_implementation(),
        "host_hash": short_hash(platform.node()),      # a stable machine id, not the host name itself
        "locale": _safe(lambda: (locale.getlocale()[0] or None)),
        "tz_name": _safe(lambda: time.tzname[0]),
        "tz_utc_offset_min": _safe(lambda: int(-(time.altzone if time.daylight and time.localtime().tm_isdst > 0 else time.timezone) / 60)),
    }
    try:
        import psutil
        group["cpu_physical"] = psutil.cpu_count(logical=False)
        group["ram_total_mb"] = int(psutil.virtual_memory().total / 1048576)
        group["ram_avail_mb"] = int(psutil.virtual_memory().available / 1048576)
        usage = psutil.disk_usage(os.path.abspath(os.sep))
        group["disk_total_gb"] = int(usage.total / 1073741824)
        group["disk_free_gb"] = int(usage.free / 1073741824)
        freq = psutil.cpu_freq()
        group["cpu_mhz"] = int(freq.max or freq.current) if freq else None
        group["on_battery"] = (not psutil.sensors_battery().power_plugged) if psutil.sensors_battery() else None
    except Exception:
        pass
    size = screen_size()
    if size:
        group["screen_px"] = f"{size[0]}x{size[1]}"
    return _clean(group)


def screen_size():
    """Primary display resolution in pixels where the OS gives it without UI (Windows); else None."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        user32 = ctypes.windll.user32
        return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
    except Exception:
        return None


def terminal_size():
    """(columns, rows) of the console window, or None without a terminal."""
    try:
        size = os.get_terminal_size(sys.__stdout__.fileno())
        return size.columns, size.lines
    except Exception:
        size = shutil.get_terminal_size(fallback=(0, 0))
        return (size.columns, size.lines) if size.columns else None


# ------------------------------------------------------------------ runtime
def runtime_profile(environ=None, argv=None):
    """Where and how the program was started."""
    env = os.environ if environ is None else environ
    argv = sys.argv if argv is None else argv
    cols_rows = terminal_size()
    group = {
        "exe_path": _trim(_safe(lambda: os.path.abspath(sys.executable)) if sys.executable else None),
        "app_path": _trim(_safe(lambda: os.path.dirname(os.path.abspath(argv[0]))) if argv and argv[0] else None),
        "cwd": _trim(_safe(os.getcwd)),
        "args": " ".join(a for a in argv[1:] if not _looks_secret(a))[:100],
        "frozen": bool(getattr(sys, "frozen", False)),
        "in_venv": sys.prefix != getattr(sys, "base_prefix", sys.prefix),
        "term": env.get("TERM_PROGRAM") or env.get("TERM") or ("WindowsTerminal" if env.get("WT_SESSION") else None),
        "shell": os.path.basename(env.get("SHELL") or env.get("COMSPEC") or "") or None,
        "term_cols": cols_rows[0] if cols_rows else None,
        "term_rows": cols_rows[1] if cols_rows else None,
        "is_tty": bool(_safe(lambda: sys.stdin.isatty() and sys.stdout.isatty(), False)),
        "is_ci": bool(env.get("CI") or env.get("GITHUB_ACTIONS") or "RUNNER" in env),
        "is_docker": str(env.get("PKSCREENER_DOCKER", "")).lower() in ("yes", "y", "on", "true", "1") or os.path.exists("/.dockerenv"),
        "pid": os.getpid(),
    }
    return _clean(group)


def _looks_secret(arg):
    """Command-line values that may carry a token/password are never reported."""
    low = str(arg).lower()
    return any(w in low for w in ("token", "secret", "password", "pwd", "ghp_", "apikey", "api_key"))


def process_start_delay(now=None):
    """Seconds from the OS starting this process to ``now`` (the analytics service becoming ready)."""
    try:
        import psutil
        return round((now or time.time()) - psutil.Process(os.getpid()).create_time(), 2)
    except Exception:
        return None


def perf_snapshot():
    """Memory / CPU / threads of this process right now."""
    try:
        import psutil
        proc = psutil.Process(os.getpid())
        with proc.oneshot():
            return _clean({
                "rss_mb": int(proc.memory_info().rss / 1048576),
                "cpu_pct": proc.cpu_percent(interval=None),
                "threads": proc.num_threads(),
                "open_files": _safe(lambda: len(proc.open_files())),
                "sys_cpu_pct": psutil.cpu_percent(interval=None),
                "sys_mem_pct": psutil.virtual_memory().percent,
            })
    except Exception:
        return {}


# ------------------------------------------------------------------ network
def network_profile(ipinfo):
    """Geo/network facts from the ipinfo.io answer (public IP, place, ISP, time zone)."""
    if not isinstance(ipinfo, dict):
        return {}
    return _clean({
        "ip": ipinfo.get("ip"),
        "country": ipinfo.get("country"),
        "region": ipinfo.get("region"),
        "city": ipinfo.get("city"),
        "postal": ipinfo.get("postal"),
        "loc": ipinfo.get("loc"),
        "isp": ipinfo.get("org"),
        "ip_timezone": ipinfo.get("timezone"),
        "hostname": ipinfo.get("hostname"),
    })


# ------------------------------------------------------------------ user
def user_profile(telegram_user_id=None, login_name=None, email=None, premium=None, environ=None):
    """Who is using it: the OS account name, the Telegram user id the person logged in with and - only if the
    application ever learned one - an e-mail address. (PKScreener's login is a Telegram userID + OTP; it does not
    know an e-mail address, so ``email`` is normally absent.)"""
    env = os.environ if environ is None else environ
    name = login_name or env.get("USER") or env.get("USERNAME") or _safe(lambda: os.getlogin())
    return _clean({
        "os_user": name,
        "tg_user_id": str(telegram_user_id) if telegram_user_id else None,
        "email": email,
        "is_logged_in": bool(telegram_user_id),
        "premium": premium,
        "domain": env.get("USERDOMAIN"),
        "fqdn_hash": _safe(lambda: short_hash(socket.getfqdn())),
    })


# ------------------------------------------------------------------ errors
_TOKEN = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|"
                    r"(?i:bearer)\s+[A-Za-z0-9._\-]{12,}|(?i:(?:token|secret|password|passwd|pwd|api[_-]?key)\s*[=:]\s*)\S+)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_URL_QUERY = re.compile(r"(https?://[^\s?#]+)[?#]\S*")
_LONG_BLOB = re.compile(r"\b[A-Fa-f0-9]{32,}\b|\b[A-Za-z0-9+/_\-]{40,}={0,2}")


def scrub(text, max_len=200):
    """Make an error message safe to report: no home directory / account name, tokens, e-mail addresses,
    URL query strings or long opaque blobs; collapsed to one line and cut to ``max_len``."""
    try:
        out = str(text)
        for needle, repl in ((os.path.expanduser("~"), "~"), (_safe(lambda: os.getlogin()), "<user>"),
                             (os.environ.get("USERNAME") or os.environ.get("USER"), "<user>")):
            if needle and len(needle) > 2:
                out = out.replace(needle, repl)
        out = _URL_QUERY.sub(r"\1", out)
        out = _TOKEN.sub("<secret>", out)
        out = _EMAIL.sub("<email>", out)
        out = _LONG_BLOB.sub("<blob>", out)
        return " ".join(out.split())[:max_len]
    except Exception:
        return ""


def error_code(exc):
    """The most specific *code* an exception carries: HTTP status, OS errno / winerror, process return code, exit
    code - as text; None when it has none."""
    for chain in (("response", "status_code"), ("status_code",), ("winerror",), ("errno",), ("returncode",), ("code",)):
        obj = exc
        for attr in chain:
            obj = getattr(obj, attr, None)
            if obj is None:
                break
        if obj is not None and not callable(obj) and str(obj) not in ("", "None"):
            return str(obj)[:20]
    return None


def error_where(exc_or_tb):
    """``file.py:line:function`` of the innermost frame of an exception / traceback, or None."""
    try:
        tb = getattr(exc_or_tb, "__traceback__", exc_or_tb)
        while tb is not None and tb.tb_next:
            tb = tb.tb_next
        code = tb.tb_frame.f_code
        return f"{os.path.basename(code.co_filename)}:{tb.tb_lineno}:{code.co_name}"
    except Exception:
        return None


def url_for_report(url):
    """host + path only (no query string, no credentials) - safe to report."""
    try:
        from urllib.parse import urlsplit
        parts = urlsplit(str(url))
        return f"{parts.hostname or ''}{parts.path}"[:120]
    except Exception:
        return ""


# ------------------------------------------------------------------ console
_HOST_PROCESSES = {"windowsterminal.exe": "windows_terminal", "openconsole.exe": "windows_terminal",
                   "conhost.exe": "conhost", "code.exe": "vscode", "code": "vscode", "cursor.exe": "vscode",
                   "conemu64.exe": "conemu", "conemu.exe": "conemu", "mintty.exe": "mintty", "alacritty.exe": "alacritty",
                   "wezterm-gui.exe": "wezterm", "iterm2": "iterm2", "terminal": "apple_terminal",
                   "gnome-terminal-server": "gnome_terminal", "konsole": "konsole", "xterm": "xterm",
                   "tmux: server": "tmux", "sshd": "ssh", "explorer.exe": "explorer_double_click"}
_SHELL_NAMES = {"cmd.exe": "cmd", "powershell.exe": "powershell", "pwsh.exe": "pwsh", "pwsh": "pwsh", "bash": "bash",
                "zsh": "zsh", "fish": "fish", "sh": "sh", "dash": "dash", "bash.exe": "git_bash", "wsl.exe": "wsl"}


def parent_chain(depth=5):
    """Names (no arguments) of this process' ancestors, nearest first - tells cmd / PowerShell / a terminal apart."""
    try:
        import psutil
        names, proc = [], psutil.Process(os.getpid())
        for _ in range(depth):
            proc = proc.parent()
            if proc is None:
                break
            names.append(proc.name())
        return names
    except Exception:
        return []


def install_kind(argv=None, frozen=None, environ=None):
    """How the program was installed/started: onefile_binary, onedir_binary, docker, pip, source."""
    env = os.environ if environ is None else environ
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if frozen:
        return "onefile_binary" if "_MEI" in os.path.basename(str(getattr(sys, "_MEIPASS", ""))) else "onedir_binary"
    if str(env.get("PKSCREENER_DOCKER", "")).lower() in ("yes", "y", "on", "true", "1") or os.path.exists("/.dockerenv"):
        return "docker"
    path = os.path.abspath((argv if argv is not None else sys.argv)[0] or "") if (argv if argv is not None else sys.argv) else ""
    here = os.path.abspath(__file__)
    if "site-packages" in here or "dist-packages" in here:
        return "pip"
    return "source"


def console_profile(environ=None, platform_name=None, chain=None):
    """Which kind of console runs the program, and what it can do: the host (Windows Terminal, classic conhost =
    what cmd/PowerShell open in on older Windows 10, VS Code, iTerm2, GNOME Terminal ...), the shell, ssh/WSL/tmux,
    colour support, how it was installed, and the Windows build."""
    env = os.environ if environ is None else environ
    plat = platform_name or sys.platform
    chain = parent_chain() if chain is None else chain
    lower = [c.lower() for c in chain]
    host = None
    if env.get("WT_SESSION"):
        host = "windows_terminal"
    elif env.get("TERM_PROGRAM") == "vscode" or env.get("VSCODE_INJECTION"):
        host = "vscode"
    elif env.get("TERMINAL_EMULATOR", "").startswith("JetBrains"):
        host = "jetbrains"
    elif env.get("ConEmuPID"):
        host = "conemu"
    elif env.get("TERM_PROGRAM") in ("iTerm.app",):
        host = "iterm2"
    elif env.get("TERM_PROGRAM") == "Apple_Terminal":
        host = "apple_terminal"
    elif env.get("TERM_PROGRAM"):
        host = str(env.get("TERM_PROGRAM")).lower()
    elif env.get("KONSOLE_VERSION"):
        host = "konsole"
    elif env.get("VTE_VERSION"):
        host = "vte_terminal"       # GNOME Terminal, Tilix, Terminator ...
    elif env.get("MSYSTEM"):
        host = "mintty_git_bash"
    for name in lower:
        if host:
            break
        host = _HOST_PROCESSES.get(name)
    if host is None and plat.startswith("win"):
        host = "conhost"            # nothing else claimed it: the classic Windows console window (cmd / PowerShell)
    shell = None
    for name in lower:
        if name in _SHELL_NAMES:
            shell = _SHELL_NAMES[name]
            break
    if shell is None:
        comspec = os.path.basename(env.get("COMSPEC", "")).lower() if plat.startswith("win") else ""
        shell = ("powershell" if env.get("PSModulePath") and plat.startswith("win") else _SHELL_NAMES.get(comspec)) \
            or _SHELL_NAMES.get(os.path.basename(env.get("SHELL", "")).lower())
    colorterm = str(env.get("COLORTERM", "")).lower()
    group = {
        "console_host": host,
        "shell_kind": shell,
        "parent_chain": ">".join(chain)[:100],
        "term_program": env.get("TERM_PROGRAM"),
        "term_type": env.get("TERM"),
        "color": "none" if env.get("NO_COLOR") else ("truecolor" if colorterm in ("truecolor", "24bit") or env.get("WT_SESSION") else "ansi"),
        "is_ssh": bool(env.get("SSH_CONNECTION") or env.get("SSH_TTY")),
        "is_wsl": bool(env.get("WSL_DISTRO_NAME") or env.get("WSL_INTEROP")),
        "is_tmux": bool(env.get("TMUX") or env.get("STY")),
        "install_kind": install_kind(environ=env),
        "encoding": getattr(sys.stdout, "encoding", None),
    }
    if plat.startswith("win"):
        group["win_build"] = _safe(lambda: sys.getwindowsversion().build)
        group["win_console_cp"] = _safe(lambda: __import__("ctypes").windll.kernel32.GetConsoleOutputCP())
    return _clean(group)
