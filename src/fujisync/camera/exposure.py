"""Reading and stepping exposure settings while in live view (remote mode)."""
from dataclasses import asdict, dataclass

from fujisync.camera import codes as c
from fujisync.camera.protocol import PTPError
from fujisync.metadata import shutter_str

STEP_OPS = {
    "shutter": c.OC_FUJI_STEP_SHUTTER,
    "aperture": c.OC_FUJI_STEP_APERTURE,
    "exposure": c.OC_FUJI_STEP_EXPOSURE_BIAS,
}


@dataclass
class Exposure:
    aperture: str | None = None
    shutter: str | None = None
    exposure: str | None = None
    iso: str | None = None

    def as_dict(self):
        return asdict(self)


UNSET = 0xFFFFFFFF  # the camera is choosing this one


def f_number_str(f):
    return f"f/{round(f, 1):g}"


def _f_number(raw):
    return f_number_str(raw / 100) if raw else None


def _shutter(raw):
    return shutter_str(raw / 10000) if raw else None


def _bias(raw):
    raw &= 0xFFFF
    ev = (raw - 0x10000 if raw & 0x8000 else raw) / 1000  # signed 16-bit
    return f"{ev:+.1f} EV" if ev else "±0 EV"


def _iso(raw):
    if raw == UNSET:
        return ""
    value = raw & 0x7FFFFFFF
    return ("Auto " if raw & 0x80000000 else "") + (f"ISO {value}" if value else "")


def _read(cam, prop, decode):
    try:
        raw = cam.get_prop(prop)
    except PTPError:
        return None  # camera doesn't report this one
    return decode(raw) if isinstance(raw, int) else None


def read_f_number(cam):
    return _read(cam, c.DPC_F_NUMBER, lambda raw: raw / 100) or None


def read_shutter(cam):
    """Exposure time in seconds, or None while the camera is choosing it."""
    raw = _read(cam, c.DPC_FUJI_SHUTTER, int)
    if raw == UNSET:
        return None
    if raw:
        x = (raw & 0x7FFFFFFF) / 1000
        return (1 / x if raw & 0x80000000 else x) if x else None
    return _read(cam, c.DPC_EXPOSURE_TIME, lambda raw: raw / 10000) or None


def read(cam):
    seconds = read_shutter(cam)
    return Exposure(
        aperture=_read(cam, c.DPC_F_NUMBER, _f_number),
        shutter=shutter_str(seconds) if seconds else None,
        exposure=_read(cam, c.DPC_EXPOSURE_BIAS, _bias),
        iso=_read(cam, c.DPC_FUJI_ISO, lambda r: _iso(r).strip() or None),
    )


STEP_UP, STEP_DOWN = 1, 0  # the param is a direction flag (any non-zero = up), not a count


def step(cam, setting, delta):
    """Move a setting by `delta` clicks (+/-), one 1/3-stop click per command.

    In the camera's Auto mode, or with a physical dial not on A, aperture/shutter don't move.
    """
    if setting not in STEP_OPS:
        raise ValueError(f"unknown setting {setting!r}")
    if not cam.live:
        raise RuntimeError("not in live view")
    direction = STEP_UP if delta > 0 else STEP_DOWN
    for _ in range(abs(int(delta))):
        cam.transact(STEP_OPS[setting], [direction])
    cam.poll_events()
    return read(cam)
