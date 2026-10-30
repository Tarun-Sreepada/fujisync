"""Just enough TIFF/IFD parsing for EXIF."""
import struct

TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


class Tiff:
    def __init__(self, data, base, endian=None):
        self.d = data
        self.base = base
        self.e = endian or ("<" if data[base:base + 2] == b"II" else ">")

    def u16(self, off):
        return struct.unpack_from(self.e + "H", self.d, off)[0]

    def u32(self, off):
        return struct.unpack_from(self.e + "I", self.d, off)[0]

    def first_ifd(self):
        return self.base + self.u32(self.base + 4)

    def next_ifd(self, ifd):
        nxt = self.u32(ifd + 2 + self.u16(ifd) * 12)
        return self.base + nxt if nxt else None

    def entries(self, off, value_base=None):
        """Yield (tag, value) for the IFD at absolute offset `off`."""
        vb = self.base if value_base is None else value_base
        for i in range(self.u16(off)):
            e = off + 2 + i * 12
            tag, typ, count = struct.unpack_from(self.e + "HHI", self.d, e)
            size = TYPE_SIZES.get(typ, 1) * count
            voff = e + 8 if size <= 4 else vb + self.u32(e + 8)
            if voff + size <= len(self.d):
                yield tag, self._value(typ, count, voff, size)

    def _value(self, typ, count, off, size):
        d, e = self.d, self.e
        if typ == 2:
            return d[off:off + size].split(b"\0")[0].decode("latin1").strip()
        if typ in (5, 10):
            v = struct.unpack_from(e + ("I" if typ == 5 else "i") * 2 * count, d, off)
            vals = [v[i] / v[i + 1] if v[i + 1] else 0.0 for i in range(0, len(v), 2)]
            return vals[0] if count == 1 else vals
        fmt = {3: "H", 8: "h", 4: "I", 9: "i"}.get(typ)
        if fmt is None:
            return d[off:off + size]
        v = struct.unpack_from(e + fmt * count, d, off)
        return v[0] if count == 1 else list(v)
