"""EXIF + Fuji MakerNote parsing on a synthetic JPEG."""
import struct

from fujisync import metadata


def ifd(entries, data_start):
    """Build a little-endian IFD; entries are (tag, type, count, value_bytes)."""
    out, blob = struct.pack("<H", len(entries)), b""
    for tag, typ, count, value in entries:
        if len(value) <= 4:
            out += struct.pack("<HHI", tag, typ, count) + value.ljust(4, b"\0")
        else:
            out += struct.pack("<HHII", tag, typ, count, data_start + len(blob))
            blob += value
    return out + struct.pack("<I", 0), blob


def make_jpeg(tmp_path):
    # MakerNote: "FUJIFILM" + u32 offset to IFD (relative to MakerNote start)
    mn_entries = [(0x1401, 3, 1, struct.pack("<H", 0x600)),   # Classic Chrome
                  (0x1048, 4, 1, struct.pack("<I", 64)),      # Color Chrome Strong
                  (0x1403, 3, 1, struct.pack("<H", 400))]     # DR400
    mn_ifd, mn_blob = ifd(mn_entries, 12 + 2 + 12 * len(mn_entries) + 4)
    makernote = b"FUJIFILM" + struct.pack("<I", 12) + mn_ifd + mn_blob

    exif_entries = [(0x829D, 5, 1, struct.pack("<II", 28, 10)),   # f/2.8
                    (0x829A, 5, 1, struct.pack("<II", 1, 250)),   # 1/250
                    (0x8827, 3, 1, struct.pack("<H", 640)),
                    (0xA434, 2, 13, b"XF23mmF2 R\0\0\0"),
                    (0x927C, 7, len(makernote), makernote)]
    ifd0_entries_len = 2 + 12 * 2 + 4
    model = b"X-T30 II\0"
    exif_ifd_off = 8 + ifd0_entries_len + len(model)
    ifd0, blob0 = ifd([(0x0110, 2, len(model), model),
                       (0x8769, 4, 1, struct.pack("<I", exif_ifd_off))], 8 + ifd0_entries_len)
    exif_ifd, exif_blob = ifd(exif_entries, exif_ifd_off + 2 + 12 * len(exif_entries) + 4)
    tiff = b"II*\0" + struct.pack("<I", 8) + ifd0 + blob0 + exif_ifd + exif_blob
    app1 = b"Exif\0\0" + tiff
    jpg = b"\xff\xd8\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1 + b"\xff\xda\0\x02\xff\xd9"
    path = tmp_path / "test.jpg"
    path.write_bytes(jpg)
    return path


def test_reads_exif_and_makernote(tmp_path):
    r = metadata.read(make_jpeg(tmp_path))
    assert r["model"] == "X-T30 II"
    assert r["f_number"] == 2.8
    assert metadata.shutter_str(r["exposure_time"]) == "1/250"
    assert r["iso"] == 640
    assert r["lens_model"] == "XF23mmF2 R"
    assert r["film_simulation"] == "Classic Chrome"
    assert r["color_chrome"] == "Strong"
    assert r["development_dynamic_range"] == "DR400"


def test_non_jpeg_returns_empty(tmp_path):
    p = tmp_path / "x.jpg"
    p.write_bytes(b"not a jpeg")
    assert metadata.read(p) == {}
