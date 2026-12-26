"""Shooting settings with a menu of values, while in Wi-Fi live view (remote mode).

Film simulation, white balance, ISO and exposure compensation are properties we can write; the
camera lists the values it takes in GetDeviceInfo (0x902B). Aperture and shutter can't be written,
only moved one 1/3-stop click at a time, so for those we count the clicks and check the result.
Changes stay on the camera after disconnecting, as if made on its own dials.
"""
import math
import struct
import time
from dataclasses import dataclass

from fujisync.camera import codes as c, exposure
from fujisync.camera.protocol import PTPError

FILM = {
    1: "Provia", 2: "Velvia", 3: "Astia", 4: "Monochrome", 5: "Sepia", 6: "Pro Neg. Hi", 7: "Pro Neg. Std",
    8: "Monochrome + Ye", 9: "Monochrome + R", 10: "Monochrome + G", 11: "Classic Chrome", 12: "Acros",
    13: "Acros + Ye", 14: "Acros + R", 15: "Acros + G", 16: "Eterna", 17: "Classic Negative",
    18: "Eterna Bleach Bypass",
}
WHITE_BALANCE = {
    0x0002: "Auto", 0x0004: "Daylight", 0x0006: "Incandescent", 0x8001: "Fluorescent 1",
    0x8002: "Fluorescent 2", 0x8003: "Fluorescent 3", 0x8006: "Shade", 0x800A: "Underwater",
    0x800B: "Kelvin", 0x800C: "Custom 1", 0x800D: "Custom 2", 0x800E: "Custom 3",
}


def _iso_label(v):
    return f"Auto, up to {v & 0x7FFFFFFF}" if v & 0x80000000 else str(v)


def _bias_label(v):
    return f"{v / 1000:+.1f} EV" if v else "±0 EV"


@dataclass(frozen=True)
class Menu:
    prop: int
    fmt: str       # struct format of the value
    label: object  # value -> text


MENUS = {
    "film": Menu(c.DPC_FUJI_FILM_SIMULATION, "<H", lambda v: FILM.get(v, f"Film {v}")),
    "wb": Menu(c.DPC_WHITE_BALANCE, "<H", lambda v: WHITE_BALANCE.get(v, f"0x{v:04X}")),
    "iso": Menu(c.DPC_FUJI_ISO, "<I", _iso_label),
    "exposure": Menu(c.DPC_EXPOSURE_BIAS, "<h", _bias_label),
}

F_NUMBERS = [1, 1.1, 1.2, 1.4, 1.6, 1.8, 2, 2.2, 2.5, 2.8, 3.2, 3.5, 4, 4.5, 5, 5.6, 6.4, 7.1, 8, 9, 10, 11,
             13, 14, 16, 18, 20, 22]
SHUTTER_DENOMINATORS = [4, 5, 6, 8, 10, 13, 15, 20, 25, 30, 40, 50, 60, 80, 100, 125, 160, 200, 250, 320, 400,
                        500, 640, 800, 1000, 1250, 1600, 2000, 2500, 3200, 4000]
SHUTTERS = [30, 25, 20, 15, 13, 10, 8, 6.5, 5, 4, 3, 2.5, 2, 1.6, 1.3, 1, 1 / 1.3, 1 / 1.6, 1 / 2, 1 / 2.5, 1 / 3,
            *(1 / d for d in SHUTTER_DENOMINATORS)]
CLICKS = {  # setting -> (values in click order, reader)
    "aperture": (F_NUMBERS, exposure.read_f_number),
    "shutter": (SHUTTERS, exposure.read_shutter),
}
# Exposure program -> what the camera picks by itself. It answers OK to clicks on those and
# ignores them, so the only way to take over is on the camera.
CAMERA_PICKS = {2: ("aperture", "shutter"), 3: ("shutter",), 4: ("aperture",)}
HOW_TO_TAKE_OVER = {
    "shutter": "The camera is choosing the shutter speed. Turn its shutter dial from A to T (or to a speed), "
               "then pick it here.",
    "aperture": "The camera is choosing the aperture. Turn the lens's aperture ring off A. If the lens has no ring, "
                "set APERTURE SETTING to MANUAL in the camera's BUTTON/DIAL SETTING menu.",
    "exposure": "The camera kept its own exposure compensation. Turn that dial to C, then pick it here.",
}
_SIZES = {1: "b", 2: "B", 3: "h", 4: "H", 5: "i", 6: "I"}  # PTP data type -> struct code


def parse_options(d):
    """Fuji GetDeviceInfo (0x902B) -> {property: allowed values}. u32 count, then records of
    u32 length (incl. itself), u16 property, u16 type, u8 writable, default, current, form."""
    out, off = {}, 4
    for _ in range(struct.unpack_from("<I", d)[0] if len(d) >= 4 else 0):
        size = struct.unpack_from("<I", d, off)[0]
        rec, off = d[off + 4:off + size], off + size
        prop, kind = struct.unpack_from("<HH", rec)
        code = _SIZES.get(kind)
        if not code:
            continue
        form_at = 5 + 2 * struct.calcsize(code)
        if rec[form_at] == 2:  # a list of values
            n = struct.unpack_from("<H", rec, form_at + 1)[0]
            out[prop] = list(struct.unpack_from(f"<{n}{code}", rec, form_at + 3))
    if c.DPC_EXPOSURE_BIAS in out:  # the X-T30 II pads this one with junk after +3 EV
        values = out[c.DPC_EXPOSURE_BIAS]
        end = next((i for i in range(1, len(values)) if values[i] <= values[i - 1]), len(values))
        out[c.DPC_EXPOSURE_BIAS] = values[:end]
    return out


def _current(cam, menu):
    try:
        raw = cam.get_prop(menu.prop)
    except PTPError:
        return None
    if not isinstance(raw, int):
        return None
    size = struct.calcsize(menu.fmt)
    return struct.unpack(menu.fmt, (raw & (1 << 8 * size) - 1).to_bytes(size, "little"))[0]


def _picked_by_camera(cam, setting):
    return setting in CAMERA_PICKS.get(cam.get_prop(c.DPC_EXPOSURE_PROGRAM), ())


def _nearest(values, x):
    return min(range(len(values)), key=lambda i: abs(math.log(values[i] / x)))


def read(cam):
    """{setting: {"value", "label", "options": [[value, label], ...]}} for every menu."""
    allowed = parse_options(cam.transact(c.OC_FUJI_GET_DEVICE_INFO))
    out = {}
    for name, menu in MENUS.items():
        value = _current(cam, menu)
        options = allowed.get(menu.prop, [])
        known = value in options
        out[name] = {"value": value if known else None,
                     "label": menu.label(value) if known else None,
                     "options": [[v, menu.label(v)] for v in options]}
    for name, (values, reader) in CLICKS.items():
        now = reader(cam)
        fmt = exposure.f_number_str if name == "aperture" else exposure.shutter_str
        auto = _picked_by_camera(cam, name)
        label = fmt(now) if now else None
        out[name] = {"value": _nearest(values, now) if now and not auto else None,
                     "label": f"Auto ({label})" if auto and label else label,
                     "options": [[i, fmt(v)] for i, v in enumerate(values)]}
    return out


def choose(cam, setting, value):
    """Set a menu to one of its values. Raises RuntimeError if the camera didn't take it."""
    if setting in CLICKS:
        _click_to(cam, setting, value)
    elif setting in MENUS:
        menu = MENUS[setting]
        options = parse_options(cam.transact(c.OC_FUJI_GET_DEVICE_INFO)).get(menu.prop, [])
        if value not in options:
            raise ValueError(f"the camera doesn't offer {value!r} for {setting}")
        cam.transact(c.OC_SET_PROP, [menu.prop], struct.pack(menu.fmt, value))
        done = lambda: _current(cam, menu) == value
        if not _settled(cam, done) and not (setting == "exposure" and _click_bias(cam, menu, options, value, done)):
            raise RuntimeError(HOW_TO_TAKE_OVER.get(
                setting, f"The camera kept its own {setting} setting. Check its dials."))
    else:
        raise ValueError(f"unknown setting {setting!r}")


def _click_bias(cam, menu, options, value, done):
    """The X-T30 II answers OK to an exposure compensation write but may not apply it; try clicks."""
    before = _current(cam, menu)
    if before not in options:
        return False
    away = options.index(value) - options.index(before)
    exposure.step(cam, "exposure", 1 if away > 0 else -1)  # one first, to see whether it moves at all
    if not _settled(cam, lambda: _current(cam, menu) != before):
        return False
    now = _current(cam, menu)
    if now in options and now != value:
        exposure.step(cam, "exposure", options.index(value) - options.index(now))
    return _settled(cam, done)


def _settled(cam, done, timeout=1.0):
    end = time.monotonic() + timeout
    while True:
        cam.poll_events()
        if done():
            return True
        if time.monotonic() > end:
            return False
        time.sleep(0.05)


def _click_to(cam, setting, target, rounds=4):
    values, reader = CLICKS[setting]
    if not isinstance(target, int) or not 0 <= target < len(values):
        raise ValueError(f"no such {setting}")
    if _picked_by_camera(cam, setting):
        raise RuntimeError(HOW_TO_TAKE_OVER[setting])
    index = lambda: (lambda now: _nearest(values, now) if now else None)(reader(cam))
    stuck = RuntimeError(f"The camera didn't change the {setting}. Is that dial set to a fixed value, "
                         "or the camera in AUTO?")
    at = index()
    if at is None:  # the camera is choosing it; a click may take it over
        exposure.step(cam, setting, 1)
        if not _settled(cam, lambda: index() is not None):
            raise stuck
        at = index()
    for _ in range(rounds):
        if at == target:
            return
        before = at
        exposure.step(cam, setting, target - at)
        _settled(cam, lambda: index() == target)
        at = index()
        if at is None or at == before:
            break
    if at == target:
        return
    if at is None:
        raise stuck
    raise RuntimeError(f"The {setting} stopped at {read(cam)[setting]['label']}. That may be the limit "
                       "for this lens or dial position.")
