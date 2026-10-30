import struct

from fujisync.camera.protocol import parse_events, parse_init_name, parse_object_info
from mock_camera import Photo


def test_init_name_reads_after_guid():
    name = "X-T30 II".encode("utf-16-le") + b"\0\0"
    ack = struct.pack("<II", 2, 1) + bytes(16) + name + struct.pack("<I", 0x10000)
    assert parse_init_name(ack) == "X-T30 II"


def test_init_name_garbage_falls_back():
    assert parse_init_name(bytes(30)) == "camera"


def test_object_info_roundtrip():
    info = parse_object_info(3, Photo("DSCF0001.JPG", "20261030T120000", b"x" * 1234).object_info())
    assert (info.handle, info.name, info.size, info.width, info.height) == (3, "DSCF0001.JPG", 1234, 6240, 4160)
    assert info.key == "DSCF0001.JPG|20261030T120000"


def test_events():
    d = struct.pack("<H", 2) + struct.pack("<HI", 0xDF00, 6) + struct.pack("<HI", 0xD222, 26)
    assert parse_events(d) == [(0xDF00, 6), (0xD222, 26)]
