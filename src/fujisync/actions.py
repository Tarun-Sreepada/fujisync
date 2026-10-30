"""User-level actions shared by the CLI and the web app."""
from contextlib import contextmanager
from pathlib import Path

from fujisync.config import PHOTO_DIR
from fujisync.bluetooth import wifi
from fujisync.camera import FujiCamera, transfer
from fujisync.library import indexer


@contextmanager
def connected_camera(live=False):
    """Wake the camera over BLE, join its Wi-Fi, and hold a PTP session open."""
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


def sync_thumbnails():
    with connected_camera() as cam:
        return transfer.sync_thumbnails(cam)


def download(keys=None, dest: Path = PHOTO_DIR):
    with connected_camera() as cam:
        transfer.download(cam, dest, keys)
    indexer.index([dest])


def open_live_session():
    """Returns a camera in live view; caller must close() it."""
    with connected_camera(live=True) as cam:
        return cam
