"""Wire format: PTP containers over TCP, plus the payload parsers Fuji uses."""
import struct
from dataclasses import dataclass

from fujisync.camera.codes import FUJI_PROTOCOL_VERSION


class PTPError(Exception):
    def __init__(self, op, code):
        super().__init__(f"op 0x{op:04X} failed: 0x{code:04X}")
        self.op, self.code = op, code


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(min(n - len(buf), 1 << 20))
        if not chunk:
            raise ConnectionError("camera closed the connection")
        buf += chunk
    return bytes(buf)


def pack_container(ctype, code, tid, payload=b""):
    return struct.pack("<IHHI", 12 + len(payload), ctype, code, tid) + payload


def read_container(sock):
    """Returns (type, code, payload)."""
    length = struct.unpack("<I", recv_exact(sock, 4))[0]
    rest = recv_exact(sock, length - 4)
    ctype, code, _tid = struct.unpack_from("<HHI", rest)
    return ctype, code, rest[8:]


def init_request(name=None):
    """Fuji's PTP/IP Init Command Request (fixed GUID, as libfuji sends)."""
    from fujisync import settings
    name = name or settings.client_name()
    name16 = name.encode("utf-16-le")[:52].ljust(54, b"\0")
    return struct.pack("<III4I", 0x52, 1, FUJI_PROTOCOL_VERSION,
                       0x5D48A5AD, 0x0B7FB287, 0xD0DED5D3, 0) + name16


def parse_init_name(resp):
    """Camera name from the Init Command Ack (bytes after the length field):
    type u32, connection number u32, GUID[16], UTF-16LE name + NUL, version u32."""
    raw = resp[24:]
    end = next((i for i in range(0, len(raw) - 1, 2) if raw[i:i + 2] == b"\0\0"), len(raw) & ~1)
    name = raw[:end].decode("utf-16-le", "replace").strip()
    return name if name and name.isprintable() else "camera"


def ptp_string(d, off):
    """PTP string: u8 char count (incl. NUL), then UTF-16LE. Returns (text, next_offset)."""
    n = d[off]
    off += 1
    return d[off:off + n * 2].decode("utf-16-le", "replace").rstrip("\0"), off + n * 2


@dataclass
class ObjectInfo:
    handle: int
    name: str
    size: int
    format: int
    width: int
    height: int
    captured: str

    @property
    def key(self):
        """Handles are positions on the card; name + capture time identifies a photo."""
        return f"{self.name}|{self.captured}"


def parse_object_info(handle, d):
    _storage, fmt, _prot, size = struct.unpack_from("<IHHI", d, 0)
    width, height = struct.unpack_from("<II", d, 26)
    name, off = ptp_string(d, 52)
    captured, _ = ptp_string(d, off)
    return ObjectInfo(handle, name, size, fmt, width, height, captured)


def parse_events(d):
    """EventsList (D212): u16 count, then (u16 property, u32 value) pairs."""
    count = struct.unpack_from("<H", d)[0]
    return [struct.unpack_from("<HI", d, 2 + i * 6) for i in range(count)]
