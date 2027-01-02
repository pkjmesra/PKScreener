"""
Routes everything the application prints into the right window.

Windows (buffers): ``cmd`` (instructions / precursor text of the command window),
``main`` (banner + scan progress), ``final`` (full-width final results),
``jit`` (live per-stock results) and ``logs``.

Routing is decided by the *phase* the app is in plus optional explicit channels:

* phase ``command`` (default, between prompts)  -> cmd
* phase ``scan``    (data load + scanning)      -> main
* phase ``final``   (result tables)             -> final
* channel override (e.g. the banner)            -> that buffer

Phase/channel switches travel *in-band* (private OSC sequences written into the
same byte stream as the text), because the pty reader thread is asynchronous: an
out-of-band flag would race with text that has been printed but not yet read.
"""
import re
import threading

OSC_PREFIX = "\x1b]777;pk;"
_MARK = re.compile(r"\x1b\]777;pk;([a-z]+)=([\w-]*)\x07")
PHASE_TARGET = {"command": "cmd", "scan": "main", "final": "final"}

# The Command window is for inputs only (prompts, menus, what the user typed). Status lines the app prints
# between two prompts - what was chosen, what is being cached, how many stocks were found, notes - are
# progress, and go to the Banner & Progress window instead.
_STATUS = re.compile(
    r"^\s*(?:\[\+\]\s*)?(?:"
    r"You chose|As of .*You chose|Caching|Found\b|Pipe Results Found|Notes:?|Results saved|Saved\b|"
    r"Scan results for|Running (?:the piped|final analysis)|Finished running|Updating candles|"
    r"Downloaded\b|Using Period|Adding \d+ stocks|Starting (?:Stock Screening|download)|"
    r"Automatically Using|Time taken|Total time"
    r")", re.I)
_DONE = re.compile(r"^\s*\[\+\].*\bCompleted\b", re.I)
_NOTE_ITEM = re.compile(r"^\s*(?:\[\+\]\s*)?\d+\.\s*\S")
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

# The Command window keeps only what the user must act on: menu rows, questions, prompts, and the
# validation message for a bad answer. Every other "[+]" line is progress (the Banner & Progress window).
_PROGRESS_MARK = re.compile(r"^\s*\[\+\]")
_MENU_ROW = re.compile(r"^\s*(?:\[\+\]\s*)?[A-Za-z0-9]{1,3}\s*(?:>|\)|\.\s)\s*\S")
_INPUT_CUE = re.compile(
    r"select option|\benter\b|\bpress\b(?!\s+ctrl\+c)|\(y/n\)|\[y/n\]|\by/n\b|yes/no|would you like|do you want|"
    r"\bcontinue\b|\?|please enter|try again|valid (?:numeric )?option|\bdefault\b|»",
    re.I)
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def is_input_line(line):
    """True for a line the user must read to answer: a menu row, a question, a prompt or an input hint."""
    plain = _ANSI.sub("", line)
    return bool(_MENU_ROW.match(plain) or _INPUT_CUE.search(plain))


def is_status_line(line, in_notes=False):
    """True for a line that belongs in the Banner & Progress window rather than the Command window."""
    plain = _ANSI.sub("", line)
    if _DONE.match(plain):
        return True                     # "[+] Screening Completed..." - its "Press <Enter>" has its own prompt line
    if is_input_line(plain):
        return False
    if _STATUS.match(plain) or (in_notes and _NOTE_ITEM.match(plain)) or "=>" in plain:
        return True                     # "=>" lines are progress too: "=> Done!", "P_1_... => Running"
    return bool(_PROGRESS_MARK.match(plain))


def marker(kind, value=""):
    return f"{OSC_PREFIX}{kind}={value}\x07"


class OutputRouter:
    """File-like: ``write`` is the single entry point for stdout bytes."""

    def __init__(self, buffers, on_write=None, on_clear=None):
        self.buffers = buffers          # name -> AnsiBuffer
        self.on_write = on_write
        self.on_clear = on_clear
        self.phase = "command"
        self.channel = None
        self._in_notes = False
        self.sync_seen = set()
        self._pending = ""
        self._lock = threading.RLock()
        self._sync_cond = threading.Condition(self._lock)

    # ------------------------------------------------------------------ input
    def write(self, text):
        if not text:
            return 0
        with self._lock:
            text = self._pending + text
            self._pending = ""
            pos = 0
            for m in _MARK.finditer(text):
                self._emit(text[pos:m.start()])
                self._apply(m.group(1), m.group(2))
                pos = m.end()
            rest = text[pos:]
            cut = self._partial_marker_start(rest)
            if cut is not None:
                self._pending = rest[cut:]
                rest = rest[:cut]
            self._emit(rest)
        if self.on_write:
            self.on_write()
        return len(text)

    flush = lambda self: None  # noqa: E731

    @staticmethod
    def _partial_marker_start(rest):
        """Index where an incomplete marker begins at the end of ``rest`` (or None)."""
        i = rest.rfind("\x1b")
        if i < 0 or len(rest) - i > 64:
            return None
        tail = rest[i:]
        if "\x07" in tail:
            return None
        if OSC_PREFIX.startswith(tail) or tail.startswith(OSC_PREFIX):
            return i
        return None

    # --------------------------------------------------------------- internals
    def target(self):
        return self.channel or PHASE_TARGET.get(self.phase, "cmd")

    def _emit(self, text):
        if not text:
            return
        if self.channel is None and self.phase == "command" and "main" in self.buffers:
            for line in text.splitlines(keepends=True):
                plain = _ANSI.sub("", line).strip()
                status = is_status_line(line, self._in_notes)
                if plain:
                    self._in_notes = bool(re.match(r"^(?:\[\+\]\s*)?Notes:?", plain, re.I)) or (self._in_notes and status)
                self.buffers["main" if status else "cmd"].write(line)
            return
        self.buffers[self.target()].write(text)

    def _apply(self, kind, value):
        if kind == "phase" and value in PHASE_TARGET:
            self.phase = value
            self.channel = None
        elif kind == "ch":
            self.channel = value if value in self.buffers else None
        elif kind == "clear" and value in self.buffers:
            self.buffers[value].clear()
            if self.on_clear:
                self.on_clear(value)
        elif kind == "sync":
            self.sync_seen.add(value)
            with self._sync_cond:
                self._sync_cond.notify_all()

    def wait_sync(self, token, timeout=1.0):
        with self._sync_cond:
            return self._sync_cond.wait_for(lambda: token in self.sync_seen, timeout)
