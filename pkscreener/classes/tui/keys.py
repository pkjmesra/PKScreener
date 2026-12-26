"""
Cross-platform single-key reader that normalises keys to simple names.

Names: UP DOWN LEFT RIGHT HOME END PGUP PGDN ENTER ESC TAB BACKSPACE DELETE
and ``CHAR:<c>`` for printable characters.  ``decode_sequence`` is pure so the
escape-sequence handling can be unit-tested without a terminal.
"""
import os
import sys

from pkscreener.classes.tui import winconsole

_CSI_FINAL = {"A": "UP", "B": "DOWN", "C": "RIGHT", "D": "LEFT", "H": "HOME", "F": "END", "Z": "BACKTAB"}
_CSI_TILDE = {"1": "HOME", "3": "DELETE", "4": "END", "5": "PGUP", "6": "PGDN", "7": "HOME", "8": "END"}
_WIN_EXT = {"H": "UP", "P": "DOWN", "K": "LEFT", "M": "RIGHT", "G": "HOME", "O": "END",
            "I": "PGUP", "Q": "PGDN", "S": "DELETE"}


def decode_sequence(seq):
    """Translate a raw key sequence (as read from the tty) into a key name."""
    if not seq:
        return None
    if seq in ("\r", "\n", "\r\n"):
        return "ENTER"
    if seq in ("\x7f", "\x08"):
        return "BACKSPACE"
    if seq == "\t":
        return "TAB"
    if seq == "\x1b":
        return "ESC"
    if seq.startswith("\x1b[<") and seq[-1] in "Mm":   # SGR mouse report: button;x;y
        try:
            b, x, y = seq[3:-1].split(";")
            return f"MOUSE:{int(b)}:{int(x)}:{int(y)}:{seq[-1]}"
        except ValueError:
            return None
    if seq in ("\x1bb", "\x1b[1;3D"):   # Option+Left on macOS Terminal / xterm Alt+Left
        return "MLEFT"
    if seq in ("\x1bf", "\x1b[1;3C"):
        return "MRIGHT"
    if seq[0] == "\x1b" and len(seq) >= 3 and seq[1] in "[O":
        final = seq[-1]
        if seq[1] == "O" and final in "PQRS":          # SS3 F1-F4
            return "F" + str("PQRS".index(final) + 1)
        if seq[1] == "[" and final in "ABCD" and ";" in seq:
            mod = seq[2:-1].split(";")[-1]
            if mod.isdigit() and int(mod) >= 2:          # Shift/Alt/Ctrl + arrow = resize
                return "M" + _CSI_FINAL[final]
        if final == "~":
            code = seq[2:-1].split(";")[0]
            if code in ("11", "12", "13", "14"):         # CSI 11~..14~ F1-F4
                return "F" + str(int(code) - 10)
            if code == "15":
                return "F5"
            return _CSI_TILDE.get(code)
        if seq[1] == "[" and final in "PQRS" and seq[2:-1].strip("0123456789;") == "":
            return "F" + str("PQRS".index(final) + 1)    # CSI 1;2P style
        return _CSI_FINAL.get(final)
    if seq[0] in ("\x00", "\xe0") and len(seq) == 2:  # Windows extended keys
        return _WIN_EXT.get(seq[1])
    if len(seq) == 1:
        if seq == "\x03":
            return "CTRL_C"
        if seq == "\x0c":
            return "CTRL_L"
        if seq == "\x15":
            return "CTRL_U"
        if seq == "\x04":
            return "CTRL_D"
        if seq >= " ":
            return "CHAR:" + seq
    return None


def to_direction(key):
    """Map a key name to the legacy getKeyBoardArrowInput vocabulary."""
    if key in ("UP", "DOWN", "LEFT", "RIGHT"):
        return key
    if key == "ENTER":
        return "RETURN"
    if key in ("CHAR:c", "CHAR:C"):
        return "CANCEL"
    return None


class KeyReader:
    """Blocking reader that puts the tty in cbreak mode (Ctrl+C keeps working)."""

    def __init__(self, stream=None):
        self._stream = stream or sys.stdin
        self._fd = None
        self._saved = None

    # ------------------------------------------------------------- lifecycle
    def open(self):
        if winconsole.is_windows():
            # ANSI in/out, UTF-8, no QuickEdit. False -> console cannot do it -> classic console.
            ok, self._win_state = winconsole.enable_vt()
            return ok
        try:
            import termios
            import tty
            self._fd = self._stream.fileno()
            self._saved = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)  # ISIG stays on => Ctrl+C still raises SIGINT
            return True
        except Exception:
            self._fd = None
            return False

    def close(self):
        if winconsole.is_windows():
            winconsole.restore_console(getattr(self, "_win_state", None))
            self._win_state = None
            return
        if self._fd is not None and self._saved is not None:
            try:
                import termios
                termios.tcsetattr(self._fd, termios.TCSADRAIN, self._saved)
            except Exception:
                pass
        self._fd = None
        self._saved = None

    # ---------------------------------------------------------------- reading
    def read_key(self, timeout=0.2):
        """Return a key name, or None on timeout / unknown key."""
        raw = self._read_raw(timeout)
        return decode_sequence(raw) if raw else None

    def _read_raw(self, timeout):
        if winconsole.is_windows():
            return self._read_raw_windows(timeout)
        import select
        if self._fd is None:
            return ""
        ready, _, _ = select.select([self._fd], [], [], timeout)
        if not ready:
            return ""
        data = os.read(self._fd, 1)
        if data == b"\x1b":
            # Might be a lone ESC or the start of an escape sequence.
            while True:
                ready, _, _ = select.select([self._fd], [], [], 0.03)
                if not ready:
                    break
                data += os.read(self._fd, 1)
                if len(data) >= 3 and (data[-1:].isalpha() or data[-1:] == b"~") and data[:3] != b"\x1b[<" or (data[:3] == b"\x1b[<" and data[-1:] in (b"M", b"m")):
                    break
                if len(data) > 32:
                    break
        elif data and data[0] >= 0xC0:  # UTF-8 multi-byte lead
            need = 1 if data[0] < 0xE0 else (2 if data[0] < 0xF0 else 3)
            data += os.read(self._fd, need)
        return data.decode("utf-8", "replace")

    def _read_raw_windows(self, timeout):  # pragma: no cover - windows only
        import msvcrt
        import time
        end = time.time() + timeout
        while time.time() < end:
            if msvcrt.kbhit():
                return windows_sequence(msvcrt.getwch, msvcrt.kbhit)
            time.sleep(0.01)
        return ""


def sequence_complete(seq):
    """True once ``seq`` (starting with ESC) is a whole CSI/SS3/SGR-mouse sequence."""
    if len(seq) < 2 or seq[0] != "\x1b":
        return False
    if seq[1] == "O":
        return len(seq) >= 3
    if seq[1] != "[":
        return True                       # Alt+<char> (ESC b / ESC f ...)
    if len(seq) < 3:
        return False
    return seq[-1].isalpha() or seq[-1] in "~"  # CSI ends with a letter or '~' (SGR mouse: M / m)


def windows_sequence(getch, kbhit, wait=0.03):
    """
    Read one key from the Windows console. With ANSI input enabled arrows/mouse arrive as ESC
    sequences; without it ``msvcrt`` returns a ``\\x00``/``\\xe0`` prefix plus a scan code.
    ``getch``/``kbhit`` are injected so this can be unit-tested anywhere.
    """
    import time
    ch = getch()
    if ch in ("\x00", "\xe0"):
        return ch + getch()
    if ch != "\x1b":
        return ch
    seq = ch
    deadline = time.time() + wait
    while len(seq) < 32 and not sequence_complete(seq):
        if kbhit():
            seq += getch()
            deadline = time.time() + wait
        elif time.time() >= deadline:
            break
        else:
            time.sleep(0.002)
    return seq
