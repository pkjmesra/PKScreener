"""
Walkthrough: short, context-sensitive tips shown one at a time over the multi-window UI, from the terms of
service and login, through every menu you use for the first time, the progress and live-result windows, to
a guided reading of the result table (columns, notation, how to use them).

Everything here is plain Python (no terminal, OS or network access), so it behaves the same on macOS, Linux,
Windows, Docker and the frozen build. The only persistent state is one small JSON file in the user data
directory; every failure to read or write it is swallowed (the tips then simply show for the session). The tip
is drawn by the UI as a ``panels.Overlay`` and is switched off/on from the F5 help sheet (key ``T``) or the Help
menu, using only keys every terminal sends.

What is explained depends on what the user chose: ``choices`` holds the selection at each menu level
(``main`` X/P/C..., ``index``, ``scan``) with its menu text, and a menu option / sub-option / scan is explained
the first time it is used (its own *seen* key), or every time after the user asks for the walkthrough again.
"""
import json
import os
import re
import time

FILE_NAME = "tui_walkthrough.json"
ENV_PATH = "PKSCREENER_TUI_WALKTHROUGH"        # override the file location (tests, portable installs)

STAY_BUSY_SECONDS = 8.0                        # timed tips of a running scan make room for the next one after this long
STAY_PAGE_SECONDS = 20.0                       # a page of the result walkthrough auto-advances after this long
WIDTH = 50
WIDE = 58                                      # result pages carry more text

# Where the tip box is drawn (a window that is empty / not needed at that moment) for the window it explains.
DRAW_AT = {"cmd": "main", "main": "final", "side": "final", "final": "cmd"}
POINTER = {"cmd": "◀ Command window", "main": "▲ Progress window", "side": "▲ Debug / Live window",
           "final": "▼ Final Results window"}
FOOTER = "Click or Esc: close · F5, then T: tips off"
FOOTER_TIMED = "Click or N: next · Esc: close · F5, then T: tips off"
FOOTER_PAGES = "Auto-advances · Click or N: next · Esc: close · F5, then T: tips off"
TIMED = ("progress", "side", "live")     # shown while a scan runs: a click or N moves them on
PAGED = ("final",)                        # result tips: clicked / N / auto-advance through them

# base step names (the persisted *seen* keys start with one of these)
ORDER = ("tos", "login_userid", "login_otp", "menu_main", "menu_index", "menu_scan", "input", "progress", "side",
         "live", "final", "results_cols", "results_notation", "results_use")


def default_path():
    override = os.environ.get(ENV_PATH)
    if override:
        return override
    from PKDevTools.classes import Archiver
    return os.path.join(Archiver.get_user_data_dir(), FILE_NAME)


# ----------------------------------------------------------- what each menu means
MAIN_INFO = {
    "X": ("Scanners", "Screens stocks with one of 50+ technical scans (breakouts, volume gainers, RSI, patterns ...).",
          "First the stock universe (index), then the scan. Some scans ask a follow-up (an RSI range, a volume multiple)."),
    "P": ("Piped scanners", "Ready-made chains: each scan runs on the stocks that survived the previous one.",
          "You pick one chain; it runs every step by itself and shows the stocks that pass all of them."),
    "C": ("Intraday analysis", "Replays morning alerts and shows what a basket bought at the alert would be worth at the close or day high.",
          "Pick the stock universe, then run it for all scans, or for one scan. A summary of every scan follows."),
    "B": ("Backtests", "Runs a scan on past data to see how often its signal worked.",
          "Pick the stock universe, the scan and how many past sessions to test."),
    "G": ("Growth of 10K", "Shows what 10,000 invested on each past signal of a scan would have become.",
          "Pick the stock universe, the scan and the number of past sessions."),
    "S": ("Strategies", "Applies a trading strategy filter (e.g. a named setup) to scan results.",
          "Pick a strategy, then the stock universe it screens."),
    "F": ("Find a stock in scanners", "Finds which scans a given stock currently passes.",
          "Type the stock symbols to look up."),
    "M": ("Monitor", "A live dashboard that re-runs your scans repeatedly.", "Pick the monitor to start; Ctrl+C leaves it."),
    "D": ("Data downloads", "Downloads fresh price data so scans run on today's candles.", "Pick daily or intraday data."),
    "H": ("About / help", "Shows the version, the project links and how to get help.", "No sub-options. It offers this walkthrough again."),
    "E": ("Edit configuration", "Changes the settings (periods, volume ratio, display columns ...).",
          "It asks one setting after another; Enter keeps the current value."),
    "Y": ("View configuration", "Shows your current settings.", "No sub-options."),
    "U": ("Software update", "Checks whether a newer version exists.", "No sub-options."),
    "L": ("Collect logs", "Collects the debug log file to share with the developer.", "No sub-options."),
    "T": ("Toggle term", "Switches between long-term and short-term screening.", "Pick the term."),
}


def _first_sentence(text, limit=96):
    text = " ".join(str(text).split())
    cut = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return cut if len(cut) <= limit else cut[:limit - 1].rstrip() + "…"


# ------------------------------------------------------------------ the tips
def tip_for(step, choices, pages=None):
    """{"target", "title", "text"} of ``step`` for what the user has chosen so far, or None."""
    main = str(choices.get("main", "")).upper()
    index = choices.get("index_label") or choices.get("index") or ""
    scan = choices.get("scan_label") or choices.get("scan") or ""
    name, what, subs = MAIN_INFO.get(main, (choices.get("main_label") or "this option", "", ""))
    if step == "tos":
        return {"target": "cmd", "title": "Welcome · Terms of service",
                "text": "PKScreener is a screening tool, not investment advice: you alone decide and bear the risk of every trade. "
                        "Read the disclaimer and terms (the links above), then choose Yes to accept and continue, or No to exit. "
                        "This tour will guide you from here to your first results; F5 then T turns it off."}
    if step == "login_userid":
        return {"target": "cmd", "title": "Log in (1 of 2)",
                "text": "Enter the numeric UserID the Telegram bot @nse_pkscreener_bot gave you (send it /start followed by /otp). "
                        "Press Enter alone to keep the one shown in brackets."}
    if step == "login_otp":
        return {"target": "cmd", "title": "Log in (2 of 2)",
                "text": "Now the one-time password: send /otp to @nse_pkscreener_bot on Telegram and type what it replies. "
                        "You are not asked again until it expires."}
    if step == "menu_main":
        recap = ("(Replaying the tour: you log in once at launch with your UserID and OTP, and you are in.) "
                 if choices.get("replay") else "")
        return {"target": "cmd", "title": "Choose what to do",
                "text": recap + "Use ↑/↓ and Enter, or type the key. X = scanners, P = ready-made piped scans, "
                                "C = intraday analysis (morning alert vs close), B/G = backtests, H = help. "
                                "Try X first; each option you use for the first time gets its own explanation."}
    if step == "menu_index":
        head = f"You chose {name}. " + (what + " " if what else "")
        if main in ("D", "H", "Y", "U", "L", "E", "T", "M"):
            return {"target": "cmd", "title": f"{name}", "text": head + subs}
        return {"target": "cmd", "title": f"{name}: pick the stocks",
                "text": head + "Next you pick the stock universe, e.g. 12 = every Nifty stock, 1 = Nifty 50, W = your own watchlist, "
                               "0 = type symbols. " + subs}
    if step == "menu_scan":
        where = f"Stocks: {index}. " if index else ""
        if main == "P":
            body = "Each entry is a chain of scans run one after the other; only stocks passing every step are shown."
        elif main == "C":
            body = "Pick the scan whose morning alerts you want compared with the close."
        else:
            body = ("Pick the scan, e.g. 1 = probable breakouts, 9 = volume gainers, 5 = RSI range. "
                    "Some scans ask a follow-up: answer it, or press Enter for the default.")
        return {"target": "cmd", "title": f"{name}: pick the scan", "text": where + body}
    if step == "input":
        return {"target": "cmd", "title": "Answering a question",
                "text": "Type your answer and press Enter. Enter alone takes the default shown in brackets. Esc clears what you typed."}
    if step == "progress":
        what_run = f"“{scan}” on {index}" if scan and index else (scan or name)
        extra = " When it ends, a summary of every scan follows." if main == "C" else ""
        return {"target": "main", "title": f"Running: {what_run}",
                "text": "The scan has begun. Progress shows the data load and then a bar counting the stocks checked; "
                        "stocks that pass are counted as 'Found'. P pauses/resumes, S (or Ctrl+C) stops." + extra}
    if step == "side":
        return {"target": "side", "title": "Watch results arrive (optional)",
                "text": "Press D (or Ctrl+L) while the scan runs to open the Live / Debug window. Click it or press F3, "
                        "then Enter, to flip between live results and debug logs. It closes when the results are in."}
    if step == "live":
        return {"target": "side", "title": "Live results: reading a line",
                "text": "Every stock that passes appears as one line: # (order found) · Stock (NSE symbol) · LTP (last price) · "
                        "%Chng (change since the previous close) · volume (today's volume vs its recent average) · "
                        "then every other column as name=value. Nothing is final until the scan ends."}
    if step == "final":
        return {"target": "final", "title": "Your results are in",
                "text": "The table is in the Final Results window (F4): scroll with the arrows or the mouse, hover any code for its meaning. "
                        "Next: what each column and notation means, and how to use them. Pick another scan in the Command window any time."}
    if pages and step in pages:
        return pages[step]
    return None


def classify_prompt(plain, keys=None):
    """Which tip a prompt deserves: ``keys`` are the keys of the arrow-menu on screen (None for a text prompt)."""
    low = str(plain).lower()
    if "terms of service" in low or "disclaimer" in low:
        return "tos"
    if "otp" in low:
        return "login_otp"
    if "userid" in low or "user id" in low:
        return "login_userid"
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
    if "press" in low and ("enter" in low or "any key" in low):
        return None
    return "input"


def quick_start_lines(choices=None):
    """The same guidance as plain text (classic console, or when the Help menu is asked for a walkthrough)."""
    lines = ["", "  [+] Quick start", ""]
    choices = dict(choices or {"main": "X"})
    for step in ("tos", "login_userid", "login_otp", "menu_main", "menu_index", "menu_scan", "progress", "side", "live", "final"):
        t = tip_for(step, choices)
        lines.append(f"  {t['title']}")
        lines.append(f"      {t['text']}")
    lines += ["  Reading the results", "      Columns: Stock = NSE symbol; LTP = last price; Ch% = change since the previous close; "
              "volume = today's volume as a multiple of the recent average; BO / R = breakout level / resistance;",
              "      Trend, MA-Signal, Pattern = the scan's own signals. Hover (multi-window UI) or read the legend printed under the table.",
              "      Use: prefer stocks with price at or above BO, volume ratio well above 1, and a trend in your direction; "
              "set your stop below the breakout level; size positions so one loss is small. Not investment advice.", ""]
    return lines


# --------------------------------------------------------- reading the result table
def parse_table(lines):
    """(headers, data_lines) of the first result table in plain ``lines`` (empty when none)."""
    headers, data = [], []
    for raw in lines:
        line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", raw).rstrip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not headers:
            if "Stock" in cells:
                headers = cells
            continue
        if cells and cells[0]:                       # a continuation line of a wrapped cell has an empty first cell
            data.append(line)
    return headers, data


def result_pages(lines, main="", scan=""):
    """The result walkthrough built from what is actually on screen: {step id: tip} in order."""
    from pkscreener.classes.tui import glossary
    headers, rows = parse_table(lines)
    pages = {}
    entries = []
    for h in headers:
        hit = glossary.entry_at(h, max(0, len(h) - len(h.lstrip())))
        if hit:
            entries.append((h, hit[0], hit[1]))
    chunk = 3
    total = min(3, (len(entries) + chunk - 1) // chunk)
    for n in range(total):
        part = entries[n * chunk:(n + 1) * chunk]
        pages[f"results_cols_{n + 1}"] = {
            "target": "final", "wide": True, "title": f"Reading the columns ({n + 1}/{total})",
            "text": "\n".join(f"{h}: {_first_sentence(text)}" for h, _, text in part)}
    header_titles = {t for _, t, _ in entries}
    seen_titles, notes = set(), []
    for line in rows[:10]:
        for rx, title, text in glossary._COMPILED:
            for m in rx.finditer(line):
                if title in seen_titles or title in header_titles:
                    continue
                seen_titles.add(title)
                notes.append((m.group(0).strip()[:24], text))
    total = min(2, (len(notes) + 2) // 3)
    for n in range(total):
        part = notes[n * 3:(n + 1) * 3]
        pages[f"results_notation_{n + 1}"] = {
            "target": "final", "wide": True, "title": f"Reading the notation ({n + 1}/{total})",
            "text": "\n".join(f"{shown}: {_first_sentence(text)}" for shown, text in part)}
    use = ("How to use these for a trade: 1) Prefer rows where the price (LTP) is at or above the breakout level (BO) and the volume "
           "ratio is well above 1x: that is demand confirming the move. 2) Check the trend and MA-Signal agree with your direction. "
           "3) Decide the stop first, e.g. just below BO or the day's low, and size the position so a stop-out is a small loss. "
           "4) Watch the 52-week high/low and resistance (R) for room to run. This is information, not investment advice.")
    if main == "C":
        use = ("How to use the analysis: the basket rows compare buying at the morning alert with the close (EoD) and the day high. "
               "A scan that is positive across many days is worth trusting more; one good day is luck. Use it to pick which scans to "
               "watch, not as a promise. This is information, not investment advice.")
    elif main in ("B", "G"):
        use = ("How to use the backtest: the N-Pd columns show how the signal fared N sessions later. Prefer scans whose win rate and "
               "average gain hold across many signals, and remember past results do not guarantee future ones.")
    pages["results_use"] = {"target": "final", "wide": True, "title": "Using the results", "text": use}
    return pages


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
        self.current = None          # step on show
        self.results_provider = None     # () -> plain lines of the Final window
        self._since = 0.0
        self._queue = []             # steps still to show in this phase
        self._deferred = None        # a prompt tip waiting for the result pages to finish
        self._pages = {}
        self._order = []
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
            self.seen = {s for s in raw.get("seen", []) if isinstance(s, str)}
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

    # ----------------------------------------------------------------- keys
    def key(self, step):
        """The *seen* key of a step: what was chosen decides whether it counts as already explained."""
        c = self.choices
        main, scan = c.get("main", ""), c.get("scan", "")
        if step in ("menu_index", "menu_scan", "live"):
            return f"{step}:{main}"
        if step == "progress":
            return f"progress:{main}:{scan}"
        if step.startswith("results_") or step == "final":
            return f"{step}:{main}:{scan}"
        return step

    # ------------------------------------------------------------- controls
    @property
    def active(self):
        return not self.off

    def stop(self):
        self.off = True
        self.current, self._queue, self._deferred, self._pages = None, [], None, {}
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
        self.current, self._queue, self._deferred, self._pages = None, [], None, {}
        self.off = False
        self._save()

    # ---------------------------------------------------------------- events
    def _show(self, step):
        if self.off or step is None or self.key(step) in self.seen:
            return
        self.current, self._since = step, self.clock()

    def _done(self, step):
        self.seen.add(self.key(step))
        if self.current == step:
            self.current = None
        self._save()

    def _in_pages(self):
        return self.current is not None and self.current.startswith("results_")

    def on_prompt(self, kind):
        """The app asks something: show the tip of this kind of prompt (once per choice). Result pages being read
        are not cut off by the next prompt: its tip waits for them."""
        if self._in_pages() or self.current == "final":
            self._deferred = kind
            return
        self._queue = []
        self.current = None
        self._deferred = None
        self._show(kind)

    def on_answer(self, kind, value, label=None):
        """The user answered: that tip is done; remember what was chosen so the next tip fits it."""
        value = str(value).strip()
        if kind == "menu_main":
            self.choices = {"main": value.upper(), "main_label": label or ""}
        elif kind == "menu_index":
            self.choices.update({"index": value, "index_label": label or ""})
        elif kind == "menu_scan":
            self.choices.update({"scan": value, "scan_label": label or ""})
        if kind:
            self._done(kind)
            if self._deferred == kind:
                self._deferred = None

    def on_scan_start(self):
        self._pages = {}
        self._queue = ["progress", "side"]
        self.current = None
        self._next_queued()

    def _next_queued(self):
        self.current = None
        while self._queue and self.current is None:
            self._show(self._queue.pop(0))

    def on_live_row(self, n):
        """The first stock of a scan was found: explain a live line (once per menu)."""
        if n == 1 and self.current in (None, "side", "progress"):
            self._queue = [s for s in self._queue if s != "side"]
            self._show("live")

    def on_final(self):
        self._queue = []
        if self.current in ("progress", "side", "live"):
            self._done(self.current)
        self.current = None
        self._pages = {}
        self._show("final")

    def side_opened(self):
        if self.key("side") not in self.seen:
            self._done("side")
        if self.current == "side":
            self.current = None
        self._queue = [s for s in self._queue if s != "side"]

    def on_key(self):
        """A key press moves the timed tips of a running scan on."""
        if self.current in ("progress", "side", "live"):
            self._done(self.current)
            self._next_queued()

    def advance(self):
        """N or a click on a timed/result tip: next tip; after the last one the tip closes."""
        if self.current is not None and (self.current in ("progress", "side", "live", "final") or self._in_pages()):
            self._finish_current()

    def is_moving(self):
        """True for a tip the user moves on with a click or N (timed while running, or a result page)."""
        return self.current is not None and (self.current in TIMED + PAGED or self._in_pages())

    def click(self):
        """Mouse click on the tip: a moving tip goes to the next one (closing after the last); a prompt tip closes."""
        if self.is_moving():
            self.advance()
        else:
            self.dismiss()

    def dismiss(self):
        """Close the tip on screen at any time. The current tip counts as explained. A result tour that is closed
        counts as read as a whole; the timed tips of a scan that were not reached stay unseen and come back the
        next time their moment comes. A waiting prompt tip is released."""
        if self.current is None:
            return
        step = self.current
        inTour = step == "final" or step.startswith("results_")
        self._done(step)                        # marks the current tip seen, clears it and saves
        self._queue = []
        if inTour:
            for s in list(self._order) + list(self._pages):
                self.seen.add(self.key(s))
            self._pages, self._order = {}, []
            self._save()
        self._release_deferred()

    # --------------------------------------------------------------- display
    def _finish_current(self):
        step = self.current
        if step is None:
            return
        self._done(step)
        if step in ("progress", "side", "live"):
            self._next_queued()
        else:
            self._next_page()

    def _next_page(self):
        """Result pages come from the table on screen, built when the first one is needed."""
        if not self._pages:
            lines = self.results_provider() if self.results_provider else []
            self._pages = result_pages(lines, self.choices.get("main", ""), self.choices.get("scan", ""))
            self._order = list(self._pages)
        pending = [s for s in self._order if self.key(s) not in self.seen]
        self.current = None
        if pending:
            self._show(pending[0])
        else:
            self._pages = {}
            self._release_deferred()

    def _release_deferred(self):
        if self._deferred:
            kind, self._deferred = self._deferred, None
            self._show(kind)

    def tick(self):
        """Advance the timed tips; returns the step on show (or None)."""
        if self.current in ("progress", "side", "live", "final") or self._in_pages():
            limit = STAY_PAGE_SECONDS if (self._in_pages() or self.current == "final") else STAY_BUSY_SECONDS
            if self.clock() - self._since >= limit:
                self._finish_current()
        if self.current is None and self._deferred and not self._pages:
            self._release_deferred()
        return self.current

    def tip(self):
        """What to draw now: None, or {"draw_at", "lines": [...], "step"} (pointer line, title, text, footer)."""
        step = self.tick()
        if step is None or self.off:
            return None
        found = tip_for(step, self.choices, self._pages)
        if found is None:
            return None
        from pkscreener.classes.tui.panels import wrap_tooltip
        width = WIDE if found.get("wide") or step == "final" else WIDTH
        paras = found["text"].split("\n")
        body = []
        for i, para in enumerate(paras):
            body += wrap_tooltip(para, width)
        paged = step == "final" or step.startswith("results_")
        if paged:
            footer = FOOTER_PAGES
        elif step in TIMED:
            footer = FOOTER_TIMED
        else:
            footer = FOOTER
        lines = [POINTER[found["target"]], found["title"], ""] + body + ["", footer]
        return {"draw_at": DRAW_AT[found["target"]], "lines": lines, "step": step}
