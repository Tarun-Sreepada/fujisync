"""Live-view stream: the camera pushes JPEG frames on the video port while in remote mode."""
import struct
import threading

from fujisync import ui
from fujisync.camera.protocol import recv_exact

HEADER_LEN = 18          # u32 total length (incl. header), then 14 bytes we don't need
MAX_FRAME = 8 << 20


class LiveStream:
    """Reads frames on a background thread and keeps the newest one."""

    def __init__(self, sock):
        self.sock = sock
        self.frame = None
        self.frame_no = 0
        self.running = True
        self._cond = threading.Condition()
        threading.Thread(target=self._run, daemon=True).start()

    def _read_frame(self):
        n = struct.unpack_from("<I", recv_exact(self.sock, HEADER_LEN))[0] - HEADER_LEN
        if not 0 < n <= MAX_FRAME:
            raise ConnectionError(f"bad live-view frame length {n}")
        return recv_exact(self.sock, n)

    def _run(self):
        self.sock.settimeout(None)
        try:
            while self.running:
                jpg = self._read_frame()
                with self._cond:
                    self.frame, self.frame_no = jpg, self.frame_no + 1
                    self._cond.notify_all()
        except (OSError, ConnectionError) as e:
            ui.debug(f"live view ended: {e}")
        finally:
            self.stop()

    def wait_frame(self, after, timeout=5):
        """Block until a frame newer than `after`; returns (frame_no, jpeg) or None."""
        with self._cond:
            self._cond.wait_for(lambda: self.frame_no > after or not self.running, timeout)
            return (self.frame_no, self.frame) if self.frame_no > after else None

    def stop(self):
        self.running = False
        with self._cond:
            self._cond.notify_all()


def drain(sock):
    """Read and discard (the event socket must be read or the camera stalls)."""
    def run():
        try:
            while sock.recv(65536):
                pass
        except OSError:
            pass
    threading.Thread(target=run, daemon=True).start()
