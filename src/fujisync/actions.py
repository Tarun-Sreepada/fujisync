"""User-level actions shared by the CLI and the web app."""
from contextlib import contextmanager
from pathlib import Path

from fujisync.config import PHOTO_DIR
from fujisync.bluetooth import wifi
from fujisync.camera import FujiCamera, transfer
from fujisync.library import indexer


# Set by use_usb(): photos then come over the cable instead of Wi-Fi.
USB = False
_MAIN = None  # MainThread runner when called from other threads (the web app)


def use_usb(main=None):
    """Talk to the camera over USB (its plain USB file mode). `main` routes calls to the main
    thread, which ImageCaptureCore needs; leave it out when already on the main thread."""
    global USB, _MAIN
    USB, _MAIN = True, main


def _on_camera_thread(fn):
    return _MAIN.call(fn, timeout=None) if _MAIN else fn()


@contextmanager
def connected_camera(live=False):
    """Wake the camera over BLE, join its Wi-Fi, and hold a PTP session open.
    With use_usb(), open it over the cable instead (no Bluetooth or Wi-Fi)."""
    if USB:
        yield from _usb_camera(live)
        return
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
    def run():
        with connected_camera() as cam:
            return transfer.sync_thumbnails(cam)
    return _on_camera_thread(run)


def download(keys=None, dest: Path = PHOTO_DIR):
    def run():
        with connected_camera() as cam:
            transfer.download(cam, dest, keys)
    _on_camera_thread(run)
    indexer.index([dest])


def open_live_session():
    """Returns a camera in live view; caller must close() it."""
    with connected_camera(live=True) as cam:
        return cam
