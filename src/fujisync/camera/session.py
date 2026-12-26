"""One PTP/IP session with the camera. Follows libfuji's fuji_setup() sequence.

Never uploads or deletes: no such ops exist here. The property writes are the per-session
handshake values Fuji's phone app also sets (DF00/DF01/DF24/DF25/D227), plus the shooting
settings the user picks in live view (camera.controls).
"""
import errno
import socket
import struct
import threading
import time

from fujisync import ui
from fujisync.config import CAMERA_IP, CMD_PORT, EVENT_PORT, VIDEO_PORT
from fujisync.camera import codes as c
from fujisync.camera.liveview import LiveStream, drain
from fujisync.camera.protocol import (
    PTPError, init_request, pack_container, parse_events, parse_init_name,
    parse_object_info, read_container, recv_exact,
)


class FujiCamera:
    def __init__(self, ip=CAMERA_IP):
        self.ip = ip
        self.sock = None
        self.side_socks = []
        self.tid = 0
        self.lock = threading.RLock()  # live view polls events while the UI shoots
        self.cam_name = "?"
        self.camera_state = -1
        self.num_objects = -1
        self.stream = None             # LiveStream while in live view
        self.open_capture_tid = None

    @property
    def live(self):
        return bool(self.stream and self.stream.running)

    # ---- transport ----
    def transact(self, op, params=(), data=None, timeout=10):
        """Send one operation (+ optional data phase). Returns the data the camera sent back."""
        with self.lock:
            self.sock.settimeout(timeout)
            self.sock.sendall(pack_container(c.TYPE_CMD, op, self.tid, struct.pack(f"<{len(params)}I", *params)))
            if data is not None:
                self.sock.sendall(pack_container(c.TYPE_DATA, op, self.tid, data))
            return self._await_response(op, params)

    def _await_response(self, op, params):
        data_in = b""
        while True:
            ctype, code, payload = read_container(self.sock)
            if ctype == c.TYPE_DATA:
                data_in = payload
            elif ctype == c.TYPE_RESP:
                self.tid += 1
                ui.debug(f"op {op:04X} {[hex(p) for p in params]} -> {code:04X} ({len(data_in)}B)")
                if code != c.RC_OK:
                    raise PTPError(op, code)
                return data_in

    # ---- properties & events ----
    def get_prop(self, prop):
        d = self.transact(c.OC_GET_PROP, [prop])
        return int.from_bytes(d[:4], "little") if len(d) <= 4 else d

    def set_prop16(self, prop, value, timeout=10):
        self.transact(c.OC_SET_PROP, [prop], struct.pack("<H", value), timeout)

    def set_prop32(self, prop, value, timeout=10):
        self.transact(c.OC_SET_PROP, [prop], struct.pack("<I", value), timeout)

    def poll_events(self):
        try:
            d = self.transact(c.OC_GET_PROP, [c.DPC_EVENTS_LIST])
        except PTPError:
            return
        for prop, value in parse_events(d):
            ui.debug(f"event {prop:04X} = {value}")
            if prop == c.DPC_CAMERA_STATE:
                self.camera_state = value
            elif prop == c.DPC_OBJECT_COUNT:
                self.num_objects = value

    # ---- connection ----
    def connect(self, live=False):
        """Open a session. live=True leaves the camera in remote mode streaming live view."""
        self._open_command_socket()
        self._init_handshake()
        self._open_session()
        self._wait_for_access()
        remote = self._read_versions()
        self._set_client_mode(remote)
        if remote:
            self.set_prop32(c.DPC_REMOTE_VERSION, c.FUJI_CAM_CONNECT_REMOTE_VER)
            if self.camera_state == c.STATE_REMOTE_ACCESS:
                self._start_remote(live)
        elif live:
            raise RuntimeError("camera did not offer remote mode; live view unavailable")
        else:
            self.set_prop32(c.DPC_GET_OBJECT_VERSION, self.get_prop(c.DPC_GET_OBJECT_VERSION))
        if live:
            ui.say("Live view started.")
            return
        self._refresh_object_count()
        ui.say(f"{self.num_objects} photo(s) on the card")

    def _open_command_socket(self):
        ui.say(f"Connecting to {self.ip}:{CMD_PORT} ...")
        self.sock = _connect_retrying(self.ip, CMD_PORT)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def _init_handshake(self):
        self.sock.sendall(init_request())
        self.sock.settimeout(60)  # the camera may show an accept prompt here
        length = struct.unpack("<I", recv_exact(self.sock, 4))[0]
        resp = recv_exact(self.sock, length - 4)
        if struct.unpack_from("<I", resp)[0] == 5:
            raise ConnectionError("camera rejected the connection (INIT_FAIL)")
        self.cam_name = parse_init_name(resp)
        ui.say(f"Connected to {self.cam_name}")

    def _open_session(self):
        time.sleep(0.05)  # Fuji needs >=50 ms before OpenSession
        self.tid = 1      # ...and starts at transaction 1
        try:
            self.transact(c.OC_OPEN_SESSION, [1])
        except PTPError as e:
            if e.code != c.RC_SESSION_ALREADY_OPEN:
                raise

    def _wait_for_access(self):
        self.poll_events()
        if self.camera_state in (c.STATE_WAIT_FOR_ACCESS, -1):
            ui.say("Press OK on the camera to allow access...")
            while self.camera_state in (c.STATE_WAIT_FOR_ACCESS, -1):
                time.sleep(0.2)
                self.poll_events()
        if self.camera_state == c.STATE_MULTIPLE_TRANSFER:
            raise RuntimeError("camera is in 'send selected images' mode")

    def _read_versions(self):
        """Read the version properties (the camera expects it). Returns True if remote mode exists."""
        self.get_prop(c.DPC_GET_OBJECT_VERSION)
        self.get_prop(c.DPC_REMOTE_GET_OBJECT_VERSION)
        self.get_prop(c.DPC_IMAGE_GET_VERSION)
        remote_ver = self.get_prop(c.DPC_REMOTE_VERSION)
        ui.debug(f"camera_state={self.camera_state} remote_ver=0x{remote_ver:X}")
        return remote_ver not in (0, 0xFFFFFFFF)

    def _set_client_mode(self, remote):
        mode = c.MODE_REMOTE if (remote or self.camera_state == c.STATE_REMOTE_ACCESS) else c.MODE_VIEW_ALL_IMGS
        self.set_prop16(c.DPC_CLIENT_STATE, mode, timeout=60)
        self.poll_events()

    def _refresh_object_count(self):
        # Don't trust the event cache alone: photos taken since the last event would be missed.
        self.poll_events()
        try:
            self.num_objects = max(self.num_objects, self.get_prop(c.DPC_OBJECT_COUNT))
        except PTPError:
            pass

    # ---- remote mode ----
    def _start_remote(self, live):
        """Remote mode needs a capture session opened once; for gallery use we close it again."""
        tid = self.tid
        self.transact(c.OC_INITIATE_OPEN_CAPTURE, [0, 0])
        self.poll_events()
        time.sleep(0.05)
        self._connect_side_sockets(live)
        self.poll_events()
        if live:
            self.open_capture_tid = tid
            return
        self.transact(c.OC_TERMINATE_OPEN_CAPTURE, [tid])
        self._enter_gallery()

    def _connect_side_sockets(self, live):
        for port in (EVENT_PORT, VIDEO_PORT):
            s = socket.create_connection((self.ip, port), timeout=10)
            self.side_socks.append(s)
            if port == VIDEO_PORT and live:
                self.stream = LiveStream(s)
            else:
                drain(s)

    def _enter_gallery(self):
        self.poll_events()
        self.set_prop16(c.DPC_CAMERA_STATE, c.STATE_REMOTE_ACCESS)
        self.poll_events()
        self.poll_events()
        self.set_prop16(c.DPC_CLIENT_STATE, c.MODE_REMOTE_IMG_VIEW)
        self.poll_events()
        self.get_prop(c.DPC_REMOTE_GET_OBJECT_VERSION)
        self.set_prop32(c.DPC_REMOTE_GET_OBJECT_VERSION, 5)
        self.poll_events()

    def shoot(self):
        """Take a picture while in live view (standard PTP InitiateCapture)."""
        if not self.live:
            raise RuntimeError("not in live view")
        self.poll_events()
        self.transact(c.OC_INITIATE_CAPTURE, [0, 0], timeout=30)
        self.poll_events()

    def capture_preview(self):
        """A 640x480 JPEG of the last photo taken; b"" while the camera is still working on it."""
        return self.transact(c.OC_FUJI_GET_CAPTURE_PREVIEW)

    # ---- objects ----
    def object_info(self, handle):
        return parse_object_info(handle, self.transact(c.OC_GET_OBJECT_INFO, [handle]))

    def objects(self):
        """ObjectInfo for every photo on the card (handles are 1..count)."""
        for handle in range(1, self.num_objects + 1):
            yield self.object_info(handle)

    def thumbnail(self, handle):
        return self.transact(c.OC_GET_THUMB, [handle], timeout=20)

    def read_partial(self, handle, offset, length):
        return self.transact(c.OC_GET_PARTIAL_OBJECT, [handle, offset, length], timeout=30)

    def set_full_size_mode(self, on):
        """D227=1 makes the camera report and send the real full file."""
        self.poll_events()
        self.set_prop16(c.DPC_ENABLE_CORRECT_FILE_SIZE, 1 if on else 0)

    # ---- teardown ----
    def close(self):
        if self.live:
            self.stream.stop()
            self._quietly(self.transact, c.OC_TERMINATE_OPEN_CAPTURE, [self.open_capture_tid], timeout=3)
        if self.sock:
            self._quietly(self.transact, c.OC_CLOSE_SESSION, timeout=3)
        for s in filter(None, [self.sock, *self.side_socks]):
            self._quietly(s.close)

    @staticmethod
    def _quietly(fn, *args, **kwargs):
        try:
            fn(*args, **kwargs)
        except Exception:
            pass


# The link can still be settling right after joining (macOS especially): no address yet, or no route.
_NOT_READY = (errno.EADDRNOTAVAIL, errno.ENETUNREACH, errno.EHOSTUNREACH)


def _connect_retrying(ip, port, attempts=10, delay=1):
    for i in range(attempts):
        try:
            return socket.create_connection((ip, port), timeout=10)
        except OSError as e:
            if e.errno not in _NOT_READY or i == attempts - 1:
                raise
            time.sleep(delay)
