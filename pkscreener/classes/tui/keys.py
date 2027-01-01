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
        self._win_mouse_down = False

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
        if raw and (raw.startswith("MOUSE:") or raw in ("UP", "DOWN", "LEFT", "RIGHT", "HOME", "END", "PGUP", "PGDN", "DELETE", "MUP", "MDOWN", "MLEFT", "MRIGHT", "F1", "F2", "F3", "F4", "F5")):
            return raw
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
        try:
            event = self._read_win32_console_event(timeout)
            if event is not None:
                return event
        except Exception:
            pass
        end = time.time() + timeout
        while time.time() < end:
            if msvcrt.kbhit():
                return windows_sequence(msvcrt.getwch, msvcrt.kbhit)
            time.sleep(0.01)
        return ""

    def _read_win32_console_event(self, timeout):  # pragma: no cover - windows only
        """Read both KEY_EVENT and MOUSE_EVENT via ReadConsoleInputW (works in both Windows Terminal and legacy conhost.exe)."""
        import ctypes
        import time
        from ctypes import wintypes

        class _COORD(ctypes.Structure):
            _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

        class _UCHAR(ctypes.Union):
            _fields_ = [("UnicodeChar", wintypes.WCHAR), ("AsciiChar", ctypes.c_char)]

        class _KEY_EVENT_RECORD(ctypes.Structure):
            _fields_ = [
                ("bKeyDown", wintypes.BOOL),
                ("wRepeatCount", wintypes.WORD),
                ("wVirtualKeyCode", wintypes.WORD),
                ("wVirtualScanCode", wintypes.WORD),
                ("uChar", _UCHAR),
                ("dwControlKeyState", wintypes.DWORD),
            ]

        class _MOUSE_EVENT_RECORD(ctypes.Structure):
            _fields_ = [
                ("dwMousePosition", _COORD),
                ("dwButtonState", wintypes.DWORD),
                ("dwControlKeyState", wintypes.DWORD),
                ("dwEventFlags", wintypes.DWORD),
            ]

        class _EVENT_UNION(ctypes.Union):
            _fields_ = [("KeyEvent", _KEY_EVENT_RECORD), ("MouseEvent", _MOUSE_EVENT_RECORD)]

        class _INPUT_RECORD(ctypes.Structure):
            _fields_ = [("EventType", wintypes.WORD), ("Event", _EVENT_UNION)]

        _VK_MAP = {
            0x26: "UP", 0x28: "DOWN", 0x25: "LEFT", 0x27: "RIGHT",
            0x24: "HOME", 0x23: "END", 0x21: "PGUP", 0x22: "PGDN",
            0x2E: "DELETE", 0x70: "F1", 0x71: "F2", 0x72: "F3", 0x73: "F4", 0x74: "F5",
        }
        k32 = winconsole._kernel32()
        k32.GetStdHandle.restype = ctypes.c_void_p
        hin = k32.GetStdHandle(winconsole.STD_INPUT_HANDLE)
        if not hin:
            return None
        end = time.time() + timeout
        rec = _INPUT_RECORD()
        count = wintypes.DWORD()
        avail = wintypes.DWORD()
        while time.time() < end:
            if not k32.GetNumberOfConsoleInputEvents(hin, ctypes.byref(avail)) or avail.value == 0:
                time.sleep(0.01)
                continue
            if not k32.ReadConsoleInputW(hin, ctypes.byref(rec), 1, ctypes.byref(count)) or count.value == 0:
                return ""
            if rec.EventType == 0x0002:  # MOUSE_EVENT (legacy conhost.exe)
                me = rec.Event.MouseEvent
                x, y = int(me.dwMousePosition.X) + 1, int(me.dwMousePosition.Y) + 1
                flags = int(me.dwEventFlags)
                btn = int(me.dwButtonState)
                if flags & 0x0004:  # MOUSE_WHEELED
                    delta = ctypes.c_short((btn >> 16) & 0xFFFF).value
                    return f"MOUSE:{64 if delta > 0 else 65}:{x}:{y}:M"
                if flags & 0x0008:  # MOUSE_HWHEELED
                    delta = ctypes.c_short((btn >> 16) & 0xFFFF).value
                    return f"MOUSE:{67 if delta > 0 else 66}:{x}:{y}:M"
                if flags & 0x0001:  # MOUSE_MOVED
                    b = 32 if (btn & 1) else 35
                    return f"MOUSE:{b}:{x}:{y}:M"
                if flags == 0:
                    left_now = bool(btn & 1)
                    if left_now and not self._win_mouse_down:
                        self._win_mouse_down = True
                        return f"MOUSE:0:{x}:{y}:M"
                    if not left_now and self._win_mouse_down:
                        self._win_mouse_down = False
                        return f"MOUSE:0:{x}:{y}:m"
                continue
            if rec.EventType == 0x0001 and rec.Event.KeyEvent.bKeyDown:  # KEY_EVENT
                ke = rec.Event.KeyEvent
                ch = ke.uChar.UnicodeChar
                if ch and ch != "\x00":
                    if ch == "\x1b":
                        seq = ch
                        deadline = time.time() + 0.08
                        while len(seq) < 32 and not sequence_complete(seq):
                            if k32.GetNumberOfConsoleInputEvents(hin, ctypes.byref(avail)) and avail.value > 0:
                                if k32.ReadConsoleInputW(hin, ctypes.byref(rec), 1, ctypes.byref(count)) and count.value > 0:
                                    if rec.EventType == 0x0001 and rec.Event.KeyEvent.bKeyDown and rec.Event.KeyEvent.uChar.UnicodeChar not in ("", "\x00"):
                                        seq += rec.Event.KeyEvent.uChar.UnicodeChar
                                        deadline = time.time() + 0.08
                            elif time.time() >= deadline:
                                break
                            else:
                                time.sleep(0.002)
                        return seq
                    return ch
                mapped = _VK_MAP.get(int(ke.wVirtualKeyCode))
                if mapped:
                    if mapped in ("UP", "DOWN", "LEFT", "RIGHT") and (int(ke.dwControlKeyState) & 0x001F):
                        return "M" + mapped
                    return mapped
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


def windows_sequence(getch, kbhit, wait=0.08):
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
