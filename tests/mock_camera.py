"""A fake Fuji camera speaking PTP/IP on localhost (command, event and live-view ports).

It is strict about the bug we hit on the real X-T30 II: in remote mode, setting DF22
(GetObjectVersion) never gets an answer.
"""
import socket
import struct
import threading
import time

OK = 0x2001


def ptp_str(s):
    u = (s + "\0").encode("utf-16-le")
    return bytes([len(u) // 2]) + u


class Photo:
    def __init__(self, name, captured, data, thumb=b"\xff\xd8thumb\xff\xd9"):
        self.name, self.captured, self.data, self.thumb = name, captured, data, thumb

    def object_info(self):
        head = struct.pack("<IHHIHIIIIIIIHII", 0x10000001, 0x3801, 0, len(self.data), 0, 0, 0, 0,
                           6240, 4160, 0, 0, 0, 0, 0)
        return head + ptp_str(self.name) + ptp_str(self.captured) + ptp_str("") + ptp_str("")


# GetDeviceInfo (0x902B) as a real X-T30 II answers it in remote mode
X_T30_II_SETTINGS = (
    "0a00000016000000125004000100000000020300000002000400140000000c500400010200098002020009800a8028000000"
    "055004000102000d80020c0002000400068001800280038006000a800b800c800d800e804e00000010500300010000000002"
    "1f0048f495f5e3f630f87df9cbfa18fc65fdb3fe00004d019b02e80335058306d0071d096b0ab80b000000000000a0f66009"
    "1900000005500400010000000cd73400000001d0040001010001000212000100020003000400050006000700080009000a00"
    "0b000c000d000e000f001000110012007c0000002ad0060001ffffffffffffffff021a00900100802003008040060080800c"
    "00800019008000320080a0000000c8000000fa0000004001000090010000f40100008002000020030000e8030000e2040000"
    "40060000d0070000c4090000800c0000a00f00008813000000190000401f000010270000003200001e0000007cd106000100"
    "000000050702030100000000090d0910010000001300000045d2020001000402050000010203041400000019d00400010100"
    "0100020200000001001000000046d202000100000202000000"
)


class MockCamera:
    def __init__(self, photos, base_port):
        self.preview_polls = 0
        self.ignored_writes = set()  # answered OK but not applied, as the real camera does
        self.device_info = bytes.fromhex(X_T30_II_SETTINGS)
        self.photos = photos
        self.ports = (base_port, base_port + 1, base_port + 2)
        self.props = {0xDF00: 6, 0xDF21: 4, 0xDF22: 5, 0xDF24: 0x2000A, 0xDF25: 4, 0xD222: len(photos),
                      0x5007: 200, 0x500D: 40, 0x5010: 0xFC18, 0xD02A: 0x80000C80}  # f/2, 1/250, -1 EV, Auto 3200
        self.steps = []
        self.refuse_steps = False  # like a physical dial not set to A
        self.captures = 0
        self.ops = []
        self._events_sent = False
        self._listeners = []
        for port, target in zip(self.ports, (self._serve_command, self._serve_idle, self._serve_video)):
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            s.listen()
            self._listeners.append(s)
            threading.Thread(target=self._accept_loop, args=(s, target), daemon=True).start()

    def close(self):
        for s in self._listeners:
            s.close()

    @staticmethod
    def _accept_loop(listener, target):
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=target, args=(conn,), daemon=True).start()

    @staticmethod
    def _recv(c, n):
        b = b""
        while len(b) < n:
            x = c.recv(n - len(b))
            if not x:
                raise ConnectionError
            b += x
        return b

    def _serve_idle(self, c):
        try:
            while c.recv(1024):
                pass
        except OSError:
            pass

    def _serve_video(self, c):
        n = 0
        try:
            while True:
                jpg = b"\xff\xd8" + bytes([n % 256]) * 2000 + b"\xff\xd9"
                c.sendall(struct.pack("<I", len(jpg) + 18) + b"\0" * 14 + jpg)
                n += 1
                time.sleep(0.03)
        except OSError:
            pass

    def _serve_command(self, c):
        try:
            self._init(c)
            while self._handle(c):
                pass
        except (ConnectionError, OSError):
            pass

    def _init(self, c):
        length = struct.unpack("<I", self._recv(c, 4))[0]
        self._recv(c, length - 4)
        name = "X-T30 II".encode("utf-16-le") + b"\0\0"
        body = struct.pack("<II", 2, 1) + bytes(16) + name + struct.pack("<I", 0x10000)
        c.sendall(struct.pack("<I", 4 + len(body)) + body)

    def _handle(self, c):
        length, _t, op, tid = struct.unpack("<IHHI", self._recv(c, 12))
        params = struct.unpack(f"<{(length - 12) // 4}I", self._recv(c, length - 12))
        self.ops.append((op, params))
        data = None
        if op == 0x1016:  # SetDevicePropValue (+ data phase)
            l2 = struct.unpack("<IHHI", self._recv(c, 12))[0]
            value = int.from_bytes(self._recv(c, l2 - 12), "little")
            if params[0] == 0xDF22 and self.props[0xDF00] == 6:
                return self._hang()  # real camera never answers this in remote mode
            if params[0] not in self.ignored_writes:
                self.props[params[0]] = value
        elif op == 0x1015:
            data = self._events() if params[0] == 0xD212 else struct.pack("<I", self.props.get(params[0], 0))
        elif op == 0x1008:
            data = self.photos[params[0] - 1].object_info()
        elif op == 0x100A:
            data = self.photos[params[0] - 1].thumb
        elif op == 0x101B:
            h, off, n = params
            data = self.photos[h - 1].data[off:off + n]
        elif op == 0x100E:
            self.captures += 1
            self.preview_polls = 2  # not ready for the first polls after a shot
        elif op == 0x9022:
            self.preview_polls -= 1
            ready = self.captures if self.preview_polls < 0 else self.captures - 1
            data = b"\xff\xd8shot%d\xff\xd9" % ready if ready > 0 else b""
        elif op == 0x902B:
            data = self.device_info
        elif op in (0x902C, 0x902D, 0x902E):
            if self.refuse_steps:
                c.sendall(struct.pack("<IHHI", 12, 3, 0x2019, tid))  # DeviceBusy
                return True
            delta = 1 if params[0] else -1  # like the X-T30 II: 0 = down, non-zero = up
            self.steps.append((op, delta))
            if op == 0x902D:
                self.props[0x5007] = round(self.props[0x5007] * 2 ** (delta / 6))
            if op == 0x902E:
                self.props[0x5010] = round(self._bias() + 1000 / 3 * delta) & 0xFFFF
        if data is not None:
            c.sendall(struct.pack("<IHHI", 12 + len(data), 2, op, tid) + data)
        c.sendall(struct.pack("<IHHI", 12, 3, OK, tid))
        return op != 0x1003

    def _bias(self):
        """Exposure compensation in exact thirds, so repeated clicks don't drift."""
        raw = self.props[0x5010]
        ev = raw - 0x10000 if raw & 0x8000 else raw
        return round(ev * 3 / 1000) * 1000 / 3

    def _events(self):
        ev = [] if self._events_sent else [(0xDF00, self.props[0xDF00]), (0xD222, len(self.photos))]
        self._events_sent = True
        return struct.pack("<H", len(ev)) + b"".join(struct.pack("<HI", *e) for e in ev)

    @staticmethod
    def _hang():
        time.sleep(3600)
