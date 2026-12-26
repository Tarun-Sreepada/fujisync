"""User-level actions shared by the CLI and the web app."""
import sys
from contextlib import contextmanager
from pathlib import Path

from fujisync import ui
from fujisync.config import PHOTO_DIR
from fujisync.bluetooth import wifi
from fujisync.camera import FujiCamera, transfer
from fujisync.library import indexer


_FORCED = None  # "usb" or "wifi" when the user asked for one; None = USB if it's plugged in
_MAIN = None    # MainThread runner when called from other threads (the web app)


def configure(transport=None, main=None):
    """Pick the link: "usb", "wifi", or None to detect it on each connection. `main` routes USB
    calls to the main thread, which ImageCaptureCore needs; leave it out when already on it."""
    global _FORCED, _MAIN
    _FORCED, _MAIN = transport, main


def use_usb():
    """Should the next connection go over the cable?"""
    if _FORCED:
        return _FORCED == "usb"
    from fujisync.camera import usb
    return usb.plugged_in()


def _on_camera_thread(fn):
    """Run fn(usb) where its link needs it: USB on the main thread, Wi-Fi right here."""
    usb = use_usb()
    if usb and _MAIN:
        return _MAIN.call(lambda: fn(usb), timeout=None)
    return fn(usb)


@contextmanager
def connected_camera(live=False, usb=None):
    """Hold a PTP session open: over the cable if the camera is plugged in, otherwise by waking
    it over BLE and joining its Wi-Fi. `usb` settles it when the caller already knows."""
    if use_usb() if usb is None else usb:
        yield from _usb_camera(live)
        return
    if sys.platform == "darwin" and _FORCED != "wifi":
        ui.say("No camera found on the USB cable, so using Bluetooth and Wi-Fi.")
    wifi.wake_and_join()
    cam = FujiCamera()
    try:
        cam.connect(live=live)
        yield cam
    except BaseException:
        cam.close()
        raise
    else:
        if not live:  # a live session is closed by whoever owns it
            cam.close()


def _usb_camera(live):
    from fujisync.camera.usb import UsbCamera
    if live:
        raise RuntimeError("use the USB live session for live view")
    cam = UsbCamera()
    try:
        cam.connect()
        cam.load_objects()
        yield cam
    finally:
        cam.close()


def sync_thumbnails():
    def run(usb):
        with connected_camera(usb=usb) as cam:
            return transfer.sync_thumbnails(cam)
    return _on_camera_thread(run)


def download(keys=None, dest: Path = PHOTO_DIR):
    def run(usb):
        with connected_camera(usb=usb) as cam:
            transfer.download(cam, dest, keys)
    _on_camera_thread(run)
    indexer.index([dest])


def open_live_session():
    """Returns a camera in live view over Wi-Fi; caller must close() it."""
    with connected_camera(live=True, usb=False) as cam:
        return cam
