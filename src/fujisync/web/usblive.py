"""Live view over USB for the web app (macOS, camera in X WEBCAM mode).

Same interface as LiveSession. ImageCaptureCore only works on the main thread, so every camera
call goes through a MainThread runner; while live, its idle hook fetches frames.
"""
import threading

from fujisync import ui
from fujisync.camera.usb import LIVEVIEW_QUALITIES, LIVEVIEW_SIZES, UsbCamera


class Frames:
    """The newest frame, with the wait_frame()/running shape of the Wi-Fi LiveStream."""

    def __init__(self):
        self.frame = None
        self.frame_no = 0
        self.running = True
        self._cond = threading.Condition()

    def put(self, jpg):
        with self._cond:
            self.frame, self.frame_no = jpg, self.frame_no + 1
            self._cond.notify_all()

    def wait_frame(self, after, timeout=5):
        with self._cond:
            self._cond.wait_for(lambda: self.frame_no > after or not self.running, timeout)
            return (self.frame_no, self.frame) if self.frame_no > after else None

    def stop(self):
        self.running = False
        with self._cond:
            self._cond.notify_all()


class UsbLiveSession:
    transport = "usb"
    shots = 0
    last_shot = None

    def __init__(self, main):
        self.main = main
        self.cam = None
        self.stream = None
        self.battery = None
        self.size, self.quality = "1024", "fine"

    @property
    def on(self):
        return bool(self.stream and self.stream.running)

    def start(self):
        if self.on:
            print("Live view is already running.")
            return
        self.main.call(self._start)
        print("Live view started.")

    def _start(self):
        cam = UsbCamera()
        try:
            cam.connect()
            cam.take_control()
            cam.set_liveview(self.size, self.quality)
            cam.start_live()
            first = cam.frame()
        except BaseException:
            cam.close()
            raise
        self.cam, self.battery, self.stream = cam, cam.battery(), Frames()
        self.stream.put(first)
        self.main.idle = self._next_frame

    def _next_frame(self):
        try:
            self.stream.put(self.cam.frame())
        except Exception as e:
            ui.debug(f"usb live view ended: {e}")
            self._close()
            raise

    def settings(self):
        return {"size": self.size, "quality": self.quality, "battery": self.battery}

    def configure(self, size=None, quality=None):
        """Change frame size/quality; restarts live view on the camera if it's running."""
        if size and size not in LIVEVIEW_SIZES or quality and quality not in LIVEVIEW_QUALITIES:
            raise ValueError(f"size must be one of {list(LIVEVIEW_SIZES)}, quality one of {list(LIVEVIEW_QUALITIES)}")
        self.size, self.quality = size or self.size, quality or self.quality
        if self.on:
            self.main.call(self._restart)
        return self.settings()

    def _restart(self):
        self.cam.stop_live()
        self.cam.set_liveview(self.size, self.quality)
        self.cam.start_live()
        self.stream.put(self.cam.frame())

    def refresh_battery(self):
        if self.on:
            self.battery = self.main.call(self.cam.battery)
        return self.battery

    def shoot(self):
        raise RuntimeError("Shooting isn't available over USB in X WEBCAM mode")

    def exposure(self):
        raise RuntimeError("Exposure controls aren't available over USB in X WEBCAM mode")

    def preview(self):
        self.shoot()

    def controls(self):
        self.exposure()

    def choose(self, setting, value):
        self.exposure()

    def step(self, setting, delta):
        self.exposure()

    def stop(self):
        if not self.cam:
            return
        if threading.current_thread() is threading.main_thread():  # e.g. server shutdown
            self._close()
        else:
            self.main.call(self._close)

    def _close(self):
        self.main.idle = None
        if self.stream:
            self.stream.stop()
        if self.cam:
            self.cam.close()
        self.cam = None
