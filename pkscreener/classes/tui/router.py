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
        if text:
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
