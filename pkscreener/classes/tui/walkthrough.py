"""
First-run walkthrough: short, context-sensitive tips shown one at a time over the multi-window UI,
from login, through the menus and the progress window, to the live/debug window and the results.

Everything here is plain Python (no terminal, OS or network access), so it behaves the same on
macOS, Linux, Windows, Docker and the frozen build. The only persistent state is one small JSON
file in the user data directory; every failure to read or write it is swallowed (the tips then
simply show for the session). The tip is drawn by the UI as a ``panels.Overlay`` and is switched
off/on from the F5 help sheet (key ``T``) or the Help menu, using only keys every terminal sends.

Which tip is next depends on what the user chose: ``choices`` holds the last selection at each
menu level (``main`` = X/P/C..., ``index``) and the texts vary with it.
"""
import json
import os
import time

FILE_NAME = "tui_walkthrough.json"
ENV_PATH = "PKSCREENER_TUI_WALKTHROUGH"        # override the file location (tests, portable installs)

STAY_PROGRESS_SECONDS = 8.0                    # the progress tip makes room for the next one after this long
STAY_SIDE_SECONDS = 10.0

# Where the tip box is drawn (an empty/unneeded window) for the window it explains.
DRAW_AT = {"cmd": "main", "main": "final", "side": "final", "final": "cmd"}   # never over the banner or the results
POINTER = {"cmd": "◀ Command window", "main": "▲ Progress window", "side": "▲ Debug / Live window",
           "final": "▼ Final Results window"}
FOOTER = "F5, then T: turn tips off / on"

ORDER = ("login_userid", "login_otp", "menu_main", "menu_index", "menu_scan", "input", "progress", "side", "final")


def default_path():
    override = os.environ.get(ENV_PATH)
    if override:
        return override
    from PKDevTools.classes import Archiver
    return os.path.join(Archiver.get_user_data_dir(), FILE_NAME)


# ---------------------------------------------------------------- the tips
_MAIN_NAMES = {"X": "Scanners", "P": "Predefined piped scanners", "C": "Intraday analysis", "B": "Backtests",
               "G": "Growth of 10K", "S": "Strategies", "T": "Toggle long/short term", "H": "Help",
               "D": "Download data", "F": "Find scan option"}


def steps_for(step, choices):
    """(target window, title, text) of ``step`` for what the user has chosen so far, or None."""
    main = str(choices.get("main", "")).upper()
    index = str(choices.get("index", ""))
    what = _MAIN_NAMES.get(main, "")
    if step == "login_userid":
        return ("cmd", "Step 1 · Log in",
                "Enter the numeric UserID that the Telegram bot @nse_pkscreener_bot gave you (send it /otp). "
                "Press Enter alone to keep the one shown in brackets.")
    if step == "login_otp":
        return ("cmd", "Step 1 · Log in",
                "Now the one-time password: send /otp to @nse_pkscreener_bot on Telegram and type what it replies. "
                "You will not be asked again until it expires.")
    if step == "menu_main":
        recap = ("(Replaying the walkthrough: you log in once at launch with your UserID and the OTP from "
                 "@nse_pkscreener_bot, and you are already in.) " if choices.get("replay") else "")
        return ("cmd", "Step 2 · Choose what to do",
                recap + "Use ↑/↓ and Enter, or type the key (X, P, C ...). X = scanners, P = ready-made piped scans, "
                "C = intraday analysis (morning alert vs end of day), H = help. Pick X to start.")
    if step == "menu_index":
        if main == "C":
            return ("cmd", "Step 3 · Choose the stocks",
                    "Pick the stock universe to analyse, e.g. 12 = all Nifty stocks. Next you choose to run it "
                    "for all scans or for one scan.")
        if main == "P":
            return ("cmd", "Step 3 · Choose the stocks",
                    "Pick the stock universe the piped scans run on (12 = all Nifty stocks).")
        return ("cmd", "Step 3 · Choose the stocks",
                f"{what or 'Scanners'}: pick the stock universe to scan, e.g. 12 = all Nifty stocks, "
                "1 = Nifty 50. Type the number or move to it and press Enter.")
    if step == "menu_scan":
        where = f" on index {index}" if index else ""
        if main == "C":
            return ("cmd", "Step 4 · Choose the scan",
                    f"Pick the scan whose morning alerts you want compared with the end of the day{where}.")
        if main == "P":
            return ("cmd", "Step 4 · Choose the scan",
                    "Each entry is a chain of scans that runs one after the other; the stocks that survive "
                    "every step are shown at the end.")
        return ("cmd", "Step 4 · Choose the scan",
                f"Pick the scan{where}, e.g. 9 = volume gainers. Some scans ask a follow-up question: "
                "answer it, or press Enter for the default.")
    if step == "input":
        return ("cmd", "Answering a question",
                "Type your answer and press Enter. Enter alone takes the default shown in brackets. "
                "Esc clears what you typed.")
    if step == "progress":
        extra = " When it ends, a summary of every scan follows." if main == "C" else ""
        return ("main", "Step 5 · The scan is running",
                "Progress shows the data load and the scan. P pauses/resumes, S (or Ctrl+C) stops it." + extra)
    if step == "side":
        return ("side", "Optional · Live results and debug logs",
                "Press D (or Ctrl+L) to open the Live / Debug window while a scan runs. Click it or press F3, "
                "then Enter, to flip between live results and debug logs. It closes when the results are in.")
    if step == "final":
        return ("final", "Step 6 · Your results",
                "The tables are in the Final Results window (F4). Scroll with the arrow keys or the mouse; "
                "hover a code to see what it means. Press Enter in the Command window to choose another scan.")
    return None


def classify_prompt(plain, keys=None):
    """Which tip a prompt deserves: ``keys`` are the keys of the arrow-menu on screen (None for a text prompt)."""
    if keys is not None:
        keys = {str(k).upper() for k in keys}
        nums = [int(k) for k in keys if k.isdigit()]
        if "X" in keys and "P" in keys:
            return "menu_main"
        if nums and max(nums) >= 30:
            return "menu_scan"
        if "12" in keys and "1" in keys:
            return "menu_index"
        return None
    low = str(plain).lower()
    if "otp" in low:
        return "login_otp"
    if "userid" in low or "user id" in low:
        return "login_userid"
    if "press" in low and ("enter" in low or "any key" in low):
        return None
    return "input"


def quick_start_lines(choices=None):
    """The same guidance as plain text (classic console, or when the Help menu is asked for a walkthrough)."""
    lines = ["", "  [+] Quick start", ""]
    for step in ("login_userid", "login_otp", "menu_main", "menu_index", "menu_scan", "progress", "side", "final"):
        title, text = steps_for(step, choices or {})[1:]
        lines.append(f"  {title}")
        lines.append(f"      {text}")
    lines.append("")
    return lines


# ------------------------------------------------------------- the engine
class Walkthrough:
    """Which tip is showing now, and which ones the user has already seen."""

    def __init__(self, path=None, persist=True, clock=time.monotonic):
        self.path = path
        self.persist = bool(persist)
        self.clock = clock
        self.seen = set()
        self.off = False
        self.first_launch = True
        self.choices = {}
        self.current = None          # step id on show
        self._since = 0.0
        self._queue = []             # steps still to show in this phase (progress, then side)
        self._load()

    # -------------------------------------------------------------- storage
    def _load(self):
        if not self.persist:
            return
        try:
            with open(self.path or default_path(), "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            self.first_launch = False
            self.off = bool(raw.get("off", False))
            self.seen = {s for s in raw.get("seen", []) if s in ORDER}
        except Exception:
            self.first_launch = True        # no file (or an unreadable one): treat as the first launch

    def _save(self):
        if not self.persist:
            return
        try:
            target = self.path or default_path()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            tmp = f"{target}.{os.getpid()}.tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump({"off": self.off, "seen": sorted(self.seen)}, handle, indent=1)
            os.replace(tmp, target)
            self.first_launch = False
        except Exception:
            pass

    # ------------------------------------------------------------- controls
    @property
    def active(self):
        return not self.off

    def stop(self):
        self.off = True
        self.current, self._queue = None, []
        self._save()

    def resume(self):
        self.off = False
        self._save()

    def toggle(self):
        self.resume() if self.off else self.stop()
        return not self.off

    def restart(self):
        """Walk through everything again (Help menu): as on the very first launch. The login steps cannot
        be replayed (the user is logged in), so the first tip recaps them."""
        self.seen.clear()
        self.choices.clear()
        self.choices["replay"] = True
        self.current, self._queue = None, []
        self.off = False
        self._save()

    # ---------------------------------------------------------------- events
    def _show(self, step):
        if self.off or step is None or step in self.seen:
            return
        self.current, self._since = step, self.clock()

    def _done(self, step):
        self.seen.add(step)
        if self.current == step:
            self.current = None
        self._save()

    def on_prompt(self, kind):
        """The app asks something: show the tip of this kind of prompt (once)."""
        self._queue = []
        self.current = None
        self._show(kind)

    def on_answer(self, kind, value):
        """The user answered: that tip is done; remember what was chosen so the next tip fits it."""
        if kind == "menu_main":
            self.choices = {"main": str(value).strip().upper()}      # also ends the replay recap
        elif kind == "menu_index":
            self.choices["index"] = str(value).strip()
        if kind:
            self._done(kind)

    def on_scan_start(self):
        self._queue = [s for s in ("progress", "side") if s not in self.seen]
        self.current = None
        self._next_queued()

    def _next_queued(self):
        self.current = None
        while self._queue and self.current is None:
            self._show(self._queue.pop(0))

    def on_final(self):
        self._queue = []
        if self.current in ("progress", "side"):
            self._done(self.current)
        self.current = None
        self._show("final")

    def on_key(self):
        """A key press moves the timed busy tips on."""
        if self.current in ("progress", "side"):
            self._done(self.current)
            self._next_queued()

    def side_opened(self):
        if "side" not in self.seen:
            self._done("side")
        if self.current == "side":
            self.current = None
        self._queue = [s for s in self._queue if s != "side"]

    # --------------------------------------------------------------- display
    def tick(self):
        """Advance the timed tips; returns the step on show (or None)."""
        if self.current in ("progress", "side"):
            limit = STAY_PROGRESS_SECONDS if self.current == "progress" else STAY_SIDE_SECONDS
            if self.clock() - self._since >= limit:
                self._done(self.current)
                self._next_queued()
        return self.current

    def tip(self):
        """What to draw now: None, or {"draw_at", "lines": [...]} (pointer line, title, text, footer)."""
        step = self.tick()
        if step is None or self.off:
            return None
        found = steps_for(step, self.choices)
        if found is None:
            return None
        target, title, text = found
        from pkscreener.classes.tui.panels import wrap_tooltip
        lines = [POINTER[target], title, ""] + wrap_tooltip(text, 46) + ["", FOOTER]
        return {"draw_at": DRAW_AT[target], "lines": lines, "step": step}
