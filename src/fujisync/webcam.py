"""Virtual webcam: feed the camera's live view to a system camera other apps can pick.

Uses pyvirtualcam, which on macOS needs OBS's virtual camera installed and enabled once.
Frames come over Wi-Fi (remote-mode live view) or, on macOS, over USB in data mode.
"""
import io
from contextlib import contextmanager

import numpy as np
from PIL import Image

from fujisync import actions, ui
from fujisync.web.live import LiveSession

FPS = 30


def _decode(jpg):
    return np.asarray(Image.open(io.BytesIO(jpg)).convert("RGB"))


@contextmanager
def _wifi_frames():
    """Yields a next() that blocks up to one frame time; returns a JPEG or None."""
    live = LiveSession()
    live.start()
    last = 0

    def next_frame(timeout):
        nonlocal last
        if not live.on:
            raise ConnectionError("live view ended")
        got = live.cam.stream.wait_frame(last, timeout=timeout)
        if got:
            last, jpg = got
            return jpg
        return None

    try:
        yield next_frame
    finally:
        live.stop()


@contextmanager
def _usb_frames(size, quality):
    from fujisync.camera.usb import UsbCamera
    cam = UsbCamera()
    try:
        cam.connect()
        cam.take_control()
        cam.set_liveview(size, quality)
        cam.start_live()
        cam.frame()
        battery = cam.battery()
        ui.say("Live view started." + (f" Battery {battery}%." if battery is not None else ""))
        yield lambda timeout: cam.frame()
    finally:
        cam.close()


def _first_frame(next_frame, tries=50):
    for _ in range(tries):
        jpg = next_frame(0.2)
        if jpg:
            return _decode(jpg)
    raise RuntimeError("the camera sent no live-view frames")


def run(mirror=False, usb=None, size="1024", quality="fine"):
    """usb: True/False to force the link, None to use the cable if the camera is on it."""
    import pyvirtualcam

    usb = actions.use_usb() if usb is None else usb
    with (_usb_frames(size, quality) if usb else _wifi_frames()) as next_frame:
        img = _first_frame(next_frame)
        h, w = img.shape[:2]
        with pyvirtualcam.Camera(width=w, height=h, fps=FPS) as vcam:
            ui.say(f"Webcam on: {w}x{h} as '{vcam.device}'. Pick it in your video app; Ctrl+C to stop.")
            try:
                while True:
                    jpg = next_frame(1 / FPS)
                    if jpg:
                        img = _decode(jpg)
                        if img.shape[:2] != (h, w):  # camera changed live-view size; scale to fit
                            img = np.asarray(Image.fromarray(img).resize((w, h)))
                    vcam.send(img[:, ::-1] if mirror else img)
                    vcam.sleep_until_next_frame()
            except ConnectionError as e:
                ui.say(f"Webcam stopped: {e}")
