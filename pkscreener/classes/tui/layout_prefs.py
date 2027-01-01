"""
Remembers the window sizes a user chose in the multi-window UI, across sessions and re-launches.

Pure functions + a tiny JSON file; nothing here touches the terminal, and every failure (no
write permission, corrupt file, unknown keys) is swallowed: the UI then simply uses automatic sizes.

Stored values (all optional, ``None`` = automatic):
    cmd_w            width in columns of the Command window
    main_frac        share (0.15 - 0.85) of the remaining width that Banner & Progress takes
    top_h_scan       height in rows of the top windows while a scan is running / a menu is shown
    top_h_results    height in rows of the top windows while results are shown
    side_visible     True/False: the Debug Logs / Live Results window is shown (hidden unless the user turned it on)
"""
import json
import os

FILE_NAME = "tui_layout.json"
ENV_PATH = "PKSCREENER_TUI_LAYOUT"      # override the file location (tests, portable installs)

_INT_KEYS = {"cmd_w": (22, 1000), "top_h_scan": (6, 500), "top_h_results": (6, 500)}


def default_path():
    """``<user data dir>/tui_layout.json`` (same folder as the other per-user data)."""
    override = os.environ.get(ENV_PATH)
    if override:
        return override
    from PKDevTools.classes import Archiver
    return os.path.join(Archiver.get_user_data_dir(), FILE_NAME)


def sanitize(raw):
    """Keep only well-formed, in-range values; anything else is dropped (= automatic)."""
    clean = {}
    if not isinstance(raw, dict):
        return clean
    for key, (low, high) in _INT_KEYS.items():
        val = raw.get(key)
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        if low <= int(val) <= high:
            clean[key] = int(val)
    if isinstance(raw.get("side_visible"), bool):
        clean["side_visible"] = raw["side_visible"]
    frac = raw.get("main_frac")
    if not isinstance(frac, bool) and isinstance(frac, (int, float)) and 0.15 <= float(frac) <= 0.85:
        clean["main_frac"] = round(float(frac), 4)
    return clean


def load(path=None):
    """The saved layout as a sanitized dict ({} when absent or unreadable)."""
    try:
        with open(path or default_path(), "r", encoding="utf-8") as handle:
            return sanitize(json.load(handle))
    except Exception:
        return {}


def save(layout, path=None):
    """Atomically write ``layout``. Returns True on success; never raises."""
    try:
        target = path or default_path()
        data = sanitize(layout)
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        tmp = f"{target}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1, sort_keys=True)
        os.replace(tmp, target)
        return True
    except Exception:
        return False
