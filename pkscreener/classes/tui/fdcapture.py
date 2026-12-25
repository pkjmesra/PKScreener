"""
File-descriptor level capture of stdout/stderr.

Replacing ``sys.stdout`` is not enough: libraries such as Halo bind the *original*
stream at import time, C extensions and child processes write straight to fd 1/2.
All of that would be painted over the panels.  ``FdCapture`` points fd 1 and fd 2
at pseudo-terminals and feeds whatever is written (in order) to callbacks.

Using a pty rather than a pipe keeps ``isatty()`` true, so spinners/progress bars
keep working, and lets us report the *panel* size to libraries via TIOCSWINSZ.
"""
import codecs
import os
import struct
import threading


class FdCapture:
    def __init__(self, on_stdout, on_stderr):
        self._callbacks = {1: on_stdout, 2: on_stderr}
        self._saved = {}
        self._masters = {}
        self._slaves = {}
        self._threads = []
        self._stopping = False
        self.active = False

    def start(self, rows=24, cols=80):
        """Redirect fd 1/2. Returns a text file bound to the *real* terminal (for drawing)."""
        import pty
        import tty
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
            master, slave = pty.openpty()
            tty.setraw(slave)  # no \n -> \r\n translation, no echo
            self._masters[fd] = master
            self._slaves[fd] = slave  # kept open so we can re-attach after a subprocess ran
            os.dup2(slave, fd)
            t = threading.Thread(target=self._reader, args=(master, self._callbacks[fd]),
                                 name=f"pk-tui-fd{fd}", daemon=True)
            t.start()
            self._threads.append(t)
        self.active = True
        self.set_size(rows, cols)
        return tty_file

    def set_size(self, rows, cols):
        import fcntl
        import termios
        for master in self._masters.values():
            try:
                fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", max(1, rows), max(1, cols), 0, 0))
            except Exception:
                pass

    def _reader(self, master, callback):
        import select
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            # Never sit in a blocking read(): closing a pty master that another thread is reading
            # hangs on macOS when a forked worker still holds the slave end, so poll a stop flag.
            if self._stopping:
                try:
                    if not select.select([master], [], [], 0)[0]:
                        break
                except (OSError, ValueError):
                    break
            else:
                try:
                    if not select.select([master], [], [], 0.2)[0]:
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
            except OSError:
                pass

    def resume(self):
        """Re-attach after :meth:`restore` (fd 1/2 -> pseudo-terminals again)."""
        for fd, slave in self._slaves.items():
            os.dup2(slave, fd)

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
