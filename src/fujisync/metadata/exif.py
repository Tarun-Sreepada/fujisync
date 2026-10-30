"""Read EXIF + Fuji MakerNote fields from a JPEG or RAF into a flat dict."""
import struct

from fujisync.metadata.tags import DECODERS, EXIF_TAGS, FILM_MODES, FUJI_TAGS, MONO_MODES
from fujisync.metadata.tiff import Tiff

HEAD_BYTES = 256 * 1024
RAF_MAGIC = b"FUJIFILMCCD-RAW "


def read(path):
    """Returns decoded fields (plus 'thumbnail' bytes if embedded). {} if no EXIF."""
    data = _read_head(path)
    t_off = _find_exif(data)
    if t_off is None:
        return {}
    t = Tiff(data, t_off)
    out = _read_main_ifds(t)
    makernote = out.pop("_makernote", None)
    if isinstance(makernote, bytes) and makernote[:8] == b"FUJIFILM":
        out.update(_read_fuji_makernote(makernote))
    _extract_thumbnail(out, data, t_off)
    return _decode(out)


def _read_head(path):
    with open(path, "rb") as f:
        data = f.read(HEAD_BYTES)
        if data[:16] == RAF_MAGIC:  # RAF: EXIF lives in the embedded JPEG
            f.seek(struct.unpack_from(">I", data, 84)[0])
            data = f.read(HEAD_BYTES)
    return data


def _find_exif(data):
    """Offset of the TIFF header inside the APP1 'Exif' segment of a JPEG."""
    if data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 4 < len(data) and data[i] == 0xFF:
        marker, length = data[i + 1], struct.unpack_from(">H", data, i + 2)[0]
        if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
            return i + 10
        if marker == 0xDA:  # start of scan: no EXIF before the image data
            return None
        i += 2 + length
    return None


def _named(entries, table):
    return {table[tag]: v for tag, v in entries if tag in table}


def _read_main_ifds(t):
    ifd0 = t.first_ifd()
    out = _named(t.entries(ifd0), EXIF_TAGS)
    ifd1 = t.next_ifd(ifd0)
    if ifd1:
        out.update(_named(t.entries(ifd1), EXIF_TAGS))
    if "_exif_ifd" in out:
        out.update(_named(t.entries(t.base + out.pop("_exif_ifd")), EXIF_TAGS))
    return out


def _read_fuji_makernote(mn):
    """Always little-endian; offsets are relative to the MakerNote's own start."""
    t = Tiff(mn, 0, endian="<")
    return _named(t.entries(t.u32(8), value_base=0), FUJI_TAGS)


def _extract_thumbnail(out, data, t_off):
    off, length = out.pop("_thumb_offset", None), out.pop("_thumb_length", None)
    if off is not None and length:
        out["thumbnail"] = data[t_off + off:t_off + off + length]


def _decode(r):
    sat = r.get("saturation")
    if sat in MONO_MODES:
        r["film_simulation"] = MONO_MODES[sat]
    elif "film_mode" in r:
        r["film_simulation"] = FILM_MODES.get(r["film_mode"], f"Unknown (0x{r['film_mode']:X})")
    for key, table in DECODERS.items():
        if key in r:
            r[key] = table.get(r[key], str(r[key]))
    if isinstance(r.get("iso"), list):
        r["iso"] = r["iso"][0]
    return r


def shutter_str(t):
    if not t:
        return None
    return f"1/{round(1 / t)}" if t < 0.5 else f"{t:g}s"
