"""
File-descriptor level capture of stdout/stderr.

Replacing ``sys.stdout`` is not enough: libraries such as Halo bind the *original*
stream at import time, C extensions and child processes write straight to fd 1/2.
All of that would be painted over the panels.  ``FdCapture`` points fd 1 and fd 2
at pseudo-terminals and feeds whatever is written (in order) to callbacks.

Using a pty rather than a pipe keeps ``isatty()`` true, so spinners/progress bars
keep working, and lets us report the *panel* size to libraries via TIOCSWINSZ.

Windows has no ``pty``: there (``mode="pipe"``) fd 1/2 are pointed at anonymous pipes and the
process' STD handles are re-pointed too, so spawned workers inherit the pipes. ``isatty()`` is
false on those fds; the UI therefore also swaps ``sys.stdout`` for a tty-looking stream.
"""
import codecs
import os
import struct
import threading

from pkscreener.classes.tui import winconsole


class FdCapture:
    def __init__(self, on_stdout, on_stderr, mode=None):
        # "pty" (macOS/Linux) or "pipe" (Windows; also selectable elsewhere, which is how it is tested)
        self.mode = mode or ("pipe" if winconsole.is_windows() else "pty")
        self._callbacks = {1: on_stdout, 2: on_stderr}
        self._saved = {}
        self._masters = {}
        self._slaves = {}
        self._threads = []
        self._stopping = False
        self.active = False

    def start(self, rows=24, cols=80):
        """Redirect fd 1/2. Returns a text file bound to the *real* terminal (for drawing)."""
        for f in (os.sys.stdout, os.sys.stderr):
            try:
                f.flush()
            except Exception:
                pass
        self._stopping = False
        for fd in (1, 2):
            self._saved[fd] = os.dup(fd)
        tty_file = os.fdopen(os.dup(self._saved[1]), "w", encoding="utf-8", errors="replace")
        for fd in (1, 2):
            master, slave = self._open_channel()
            self._masters[fd] = master
            self._slaves[fd] = slave  # kept open so we can re-attach after a subprocess ran
            self._attach(fd, slave)
            t = threading.Thread(target=self._reader, args=(master, self._callbacks[fd]),
                                 name=f"pk-tui-fd{fd}", daemon=True)
            t.start()
            self._threads.append(t)
        self.active = True
        self.set_size(rows, cols)
        return tty_file

    def _open_channel(self):
        if self.mode == "pipe":
            return os.pipe()          # (read end, write end)
        import pty
        import tty
        master, slave = pty.openpty()
        tty.setraw(slave)  # no \n -> \r\n translation, no echo
        return master, slave

    def _attach(self, fd, slave):
        os.dup2(slave, fd)
        if self.mode == "pipe" and winconsole.is_windows():
            winconsole.set_std_handle(winconsole.STD_OUTPUT_HANDLE if fd == 1 else winconsole.STD_ERROR_HANDLE, fd)

    def _readable(self, master, timeout):
        """True when ``master`` has data (or is closed); never blocks longer than ``timeout``."""
        if self.mode == "pipe" and winconsole.is_windows():
            import time
            end = time.monotonic() + timeout
            while True:
                if winconsole.pipe_bytes_available(master):   # raises OSError when closed
                    return True
                if time.monotonic() >= end:
                    return False
                time.sleep(0.01)
        import select
        return bool(select.select([master], [], [], timeout)[0])

    def set_size(self, rows, cols):
        if self.mode == "pipe":
            # no TIOCSWINSZ without a pty: libraries read COLUMNS/LINES via shutil.get_terminal_size
            os.environ["COLUMNS"], os.environ["LINES"] = str(max(1, cols)), str(max(1, rows))
            return
        import fcntl
        import termios
        for master in self._masters.values():
            try:
                fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", max(1, rows), max(1, cols), 0, 0))
            except Exception:
                pass

    def _reader(self, master, callback):
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            # Never sit in a blocking read(): closing a pty master that another thread is reading
            # hangs on macOS when a forked worker still holds the slave end, so poll a stop flag.
            if self._stopping:
                try:
                    if not self._readable(master, 0):
                        break
                except (OSError, ValueError):
                    break
            else:
                try:
                    if not self._readable(master, 0.2):
                        continue
                except (OSError, ValueError):
                    break
            try:
                data = os.read(master, 65536)
            except OSError:
                break
            if not data:
                break
            try:
                text = decoder.decode(data)
                if text:
                    callback(text)
            except Exception:
                pass

    def restore(self):
        """Point fd 1/2 back at the real terminal (used on stop and while running subprocesses)."""
        for f in (os.sys.stdout, os.sys.stderr):
            try:
                f.flush()
            except Exception:
                pass
        for fd, saved in self._saved.items():
            try:
                os.dup2(saved, fd)
                if self.mode == "pipe" and winconsole.is_windows():
                    winconsole.set_std_handle(winconsole.STD_OUTPUT_HANDLE if fd == 1 else winconsole.STD_ERROR_HANDLE, fd)
            except OSError:
                pass

    def resume(self):
        """Re-attach after :meth:`restore` (fd 1/2 -> pseudo-terminals again)."""
        for fd, slave in self._slaves.items():
            self._attach(fd, slave)

    def stop(self):
        if not self.active:
            return
        self.restore()
        self.active = False
        self._stopping = True    # readers drain what is left, then leave
        # closing every slave end makes the readers see EOF; then the masters can go
        for fd in list(self._slaves.values()):
            try:
                os.close(fd)
            except OSError:
                pass
        self._slaves.clear()
        for t in self._threads:
            t.join(timeout=2)
        self._threads.clear()
        for fd in list(self._masters.values()) + list(self._saved.values()):
            try:
                os.close(fd)
            except OSError:
                pass
        self._saved.clear()
        self._masters.clear()
