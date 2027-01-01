"""
Minimal terminal emulation for the Results / Logs panels.

The legacy code paths write to stdout as if it were a real terminal: carriage
returns for spinners, ``ESC[1A`` / ``ESC[2K`` to redraw a block of lines, etc.
``AnsiBuffer`` accepts that byte stream and keeps a bounded list of lines (with
SGR colour codes preserved) so a panel can render it later.  It is pure Python
and has no dependency on rich or on a real terminal, so it is unit-testable.
"""
import re
import threading
import time

# Flags (regional-indicator pairs) and variation selectors have different widths in rich and in
# terminals, which shifts the panel border of that row; render flags as their letters instead.
_FLAG = re.compile("[\U0001F1E6-\U0001F1FF]{2}")
_ZERO_WIDTH = re.compile("[\ufe0f\u200d]")


def _sanitise(text):
    text = _FLAG.sub(lambda m: "".join(chr(ord(c) - 0x1F1E6 + 65) for c in m.group(0)), text)
    return _ZERO_WIDTH.sub("", text)


_SGR = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

# CSI sequence: ESC [ params final-byte
_CSI = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])")
# Anything else starting with ESC that we simply drop (OSC titles, charset, ...)
_OTHER_ESC = re.compile(r"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)|[()][A-Za-z0-9]|[=>78cM])")


class AnsiBuffer:
    """Thread-safe bounded line buffer that understands the common cursor codes."""

    def __init__(self, max_lines=5000):
        self.max_lines = max_lines
        self._lock = threading.RLock()
        self._pending = ""  # incomplete escape sequence carried across writes
        self.clear()

    # ------------------------------------------------------------------ state
    HOLE_TIMEOUT = 0.6  # an erase that is never rewritten becomes visible after this long

    def clear(self):
        with self._lock:
            self._holes = set()
            self._holes_since = 0.0
            self._stable = None
            self._lines = [""]
            self._row = 0
            self._replace = False  # next printable char replaces the current line
            self.version = getattr(self, "version", 0) + 1

    def max_cell_width(self, lines=None, last=3000):
        """Widest line (terminal cells, colour codes ignored) among the last ``last`` lines; cached."""
        from rich.cells import cell_len
        with self._lock:
            key = (self.version, len(lines) if lines is not None else -1)
            if getattr(self, "_mw_key", None) == key:
                return self._mw_val
            src = lines if lines is not None else self._lines
            val = 0
            for raw in src[-last:]:
                plain = _SGR.sub("", raw)
                val = max(val, cell_len(plain))
            self._mw_key, self._mw_val = key, val
            return val

    def set_text(self, text):
        """Replace the whole content at once with ``text`` (rendered off screen first): readers see the old
        content or the new, never an empty or half-written buffer, and no output stream can interfere."""
        fresh = AnsiBuffer(self.max_lines)
        fresh.write(text or "")
        with self._lock:
            self._lines = fresh._lines or [""]
            self._row = len(self._lines) - 1
            self._holes, self._stable, self._frozen = set(), None, None
            self._replace, self._pending = False, ""
            self.version += 1

    def snapshot(self, stable=False):
        """
        Return a copy of all lines (last line may be partial).

        ``stable=True`` is for painting: while lines are erased but not yet
        rewritten (scans erase + reprint their live table every tick) it returns
        the last complete state instead, so the screen never shows the gap.
        """
        with self._lock:
            if stable and self._holes and self._stable is not None \
                    and time.monotonic() - self._holes_since < self.HOLE_TIMEOUT:
                return list(self._stable)
            return list(self._lines)

    def __len__(self):
        with self._lock:
            return len(self._lines)

    def replace_head(self, count, new_lines):
        """
        Replace the first ``count`` lines in place (used to refresh a banner that sits at the top
        while output keeps arriving below it). The write cursor and pending erase "holes" are
        shifted by the size difference so a live progress bar below keeps repainting correctly.
        """
        with self._lock:
            count = max(0, min(count, len(self._lines)))
            delta = len(new_lines) - count
            self._lines[:count] = list(new_lines)
            if self._row >= count:
                self._row += delta
            else:
                self._row = min(self._row, max(0, len(new_lines) - 1))
            self._holes = {r + delta for r in self._holes if r >= count}
            self._stable = None
            self.version += 1

    # ---------------------------------------------------------------- writing
    def write(self, data):
        if not data:
            return 0
        if isinstance(data, bytes):
            data = data.decode("utf-8", "replace")
        with self._lock:
            text = _sanitise(self._pending + data)
            self._pending = ""
            i, n = 0, len(text)
            chunk = []
            while i < n:
                ch = text[i]
                if ch == "\x1b":
                    self._emit("".join(chunk)); chunk = []
                    m = _CSI.match(text, i)
                    if m:
                        self._csi(m.group(1), m.group(2), m.group(0))
                        i = m.end()
                        continue
                    m = _OTHER_ESC.match(text, i)
                    if m:
                        if m.group(0) == "\x1bc":
                            self._clear_all()
                        i = m.end()
                        continue
                    if n - i < 32 and not text[i:].endswith("\n"):
                        # looks like a truncated escape sequence; wait for more data
                        self._pending = text[i:]
                        break
                    i += 1
                    continue
                if ch == "\r":
                    self._emit("".join(chunk)); chunk = []
                    if i + 1 < n and text[i + 1] == "\n":
                        pass  # CRLF is just a newline
                    else:
                        self._replace = True
                elif ch == "\n":
                    self._emit("".join(chunk)); chunk = []
                    self._newline()
                elif ch == "\b":
                    self._emit("".join(chunk)); chunk = []
                elif ch == "\t":
                    chunk.append("    ")
                elif ch >= " " or ch == "\x1b":
                    chunk.append(ch)
                i += 1
            self._emit("".join(chunk))
            self.version += 1
        return len(data)

    # --------------------------------------------------------------- internals
    def _emit(self, s):
        if not s:
            return
        if self._replace:
            self._lines[self._row] = ""
            self._replace = False
        self._lines[self._row] += s
        self._holes.discard(self._row)

    def _make_hole(self, row):
        if not self._holes:
            self._stable = list(self._lines)  # state before this erase burst
            self._holes_since = time.monotonic()
        self._holes.add(row)

    def _newline(self):
        self._replace = False
        self._row += 1
        if self._row >= len(self._lines):
            self._lines.append("")
            self._trim()
        else:
            # revisiting an existing line (after cursor-up): overwrite it
            self._replace = True

    def _trim(self):
        extra = len(self._lines) - self.max_lines
        if extra > 0:
            del self._lines[:extra]
            self._holes = {r - extra for r in self._holes if r - extra >= 0}
            self._stable = None if self._holes else self._stable
            self._row = max(0, self._row - extra)

    def _clear_all(self):
        self._lines = [""]
        self._row = 0
        self._replace = False
        self._holes = set()
        self._stable = None

    def _csi(self, params, final, raw):
        def num(default=1):
            first = params.split(";")[0].lstrip("?")
            return int(first) if first.isdigit() else default

        if final == "m":
            # colour/style: keep it in the line so the renderer can colourise
            self._replace_guard()
            self._lines[self._row] += raw
        elif final == "A":
            self._row = max(0, self._row - num())
            self._replace = True
        elif final == "B":
            self._row = min(len(self._lines) - 1, self._row + num())
            self._replace = True
        elif final == "K":
            mode = num(0)
            if mode == 2 or (mode == 0 and self._replace):
                if self._lines[self._row]:
                    self._make_hole(self._row)
                self._lines[self._row] = ""
        elif final == "J":
            if num(0) in (2, 3):
                self._clear_all()
        elif final == "H":
            if not params or params.startswith(("1;1", ";")) or params == "1":
                self._row = 0
                self._replace = True
        # cursor visibility (?25l/h), column moves (G), etc. are ignored

    def _replace_guard(self):
        # A colour code directly after \r / cursor-up must not leave stale text.
        if self._replace:
            self._lines[self._row] = ""
            self._replace = False


class PanelStream:
    """File-like object that feeds an :class:`AnsiBuffer`; installed as sys.stdout."""

    encoding = "utf-8"
    errors = "replace"

    def __init__(self, buffer, on_write=None, isatty=True, fileno=None):
        self.buffer = buffer
        self._fileno = fileno
        self._on_write = on_write
        self._isatty = isatty

    def write(self, data):
        n = self.buffer.write(data)
        if self._on_write:
            self._on_write()
        return n

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        pass

    def isatty(self):
        return self._isatty

    def fileno(self):
        # Libraries (termcolor/halo/alive_progress) probe os.isatty(sys.stdout.fileno()) to decide
        # on colours/spinners. Report the real terminal's descriptor; we never write to it.
        if self._fileno is None:
            raise OSError("PanelStream has no file descriptor")
        return self._fileno

    def readable(self):
        return False

    def writable(self):
        return True
