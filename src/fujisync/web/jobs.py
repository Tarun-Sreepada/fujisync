"""Background jobs (one at a time: the camera only talks to one client anyway)."""
import contextlib
import io
import threading
import traceback


class LineLog(io.TextIOBase):
    """Captures printed output as lines; '\\r' progress updates replace the last line."""

    def __init__(self):
        self.lines = []
        self._cur = ""
        self._replacing = False

    def write(self, s):
        for ch in s:
            if ch in "\r\n":
                self._commit(final=ch == "\n")
            else:
                self._cur += ch
        if self._cur.strip():
            self._show(self._cur.rstrip())  # show partial lines live
        return len(s)

    def _show(self, text):
        if self._replacing and self.lines:
            self.lines[-1] = text
        else:
            self.lines.append(text)
            self._replacing = True

    def _commit(self, final):
        if self._cur.strip():
            self._show(self._cur.rstrip())
        self._cur = ""
        if final:
            self._replacing = False


class Job:
    def __init__(self):
        self._lock = threading.Lock()
        self.name = None
        self.running = False
        self.log = LineLog()
        self.error = None

    def snapshot(self):
        return {"name": self.name, "running": self.running, "log": self.log.lines[-200:],
                "error": self.error}

    def start(self, name, fn):
        """Run fn in the background; False if another job is still running."""
        with self._lock:
            if self.running:
                return False
            self.name, self.running, self.log, self.error = name, True, LineLog(), None
        threading.Thread(target=self._run, args=(fn,), daemon=True).start()
        return True

    def _run(self, fn):
        try:
            with contextlib.redirect_stdout(self.log), contextlib.redirect_stderr(self.log):
                fn()
        except SystemExit as e:
            if e.code not in (None, 0):
                self.error = str(e.code)
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            self.log.lines.append(traceback.format_exc().strip().splitlines()[-1])
        finally:
            self.running = False
