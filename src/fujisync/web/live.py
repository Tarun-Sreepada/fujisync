"""The open live-view session (remote mode), shared by the stream, shoot and stop routes."""
import threading
import time

from fujisync import actions, ui
from fujisync.camera import controls, exposure

PREVIEW_TIMEOUT_S = 15  # focusing and a long exposure come first


class LiveSession:
    transport = "wifi"

    def __init__(self):
        self.cam = None
        self.shots = 0
        self.last_shot = None  # live-view frame at the moment of the last shutter press
        self._preview = b""    # the last photo's preview, to tell when a new one has arrived

    @property
    def on(self):
        return bool(self.cam and self.cam.live)

    @property
    def stream(self):
        return self.cam.stream if self.cam else None

    def start(self):
        if self.on:
            print("Live view is already running.")
            return
        self.cam, self.shots, self.last_shot = actions.open_live_session(), 0, None
        threading.Thread(target=self._keepalive, args=(self.cam,), daemon=True).start()

    @staticmethod
    def _keepalive(cam):
        """Poll events every second, or the camera drops the session."""
        while cam.live:
            time.sleep(1)
            try:
                cam.poll_events()
            except Exception:
                cam.stream.stop()

    def shoot(self):
        if not self.on:
            raise RuntimeError("Live view is not running")
        self._preview = self.cam.capture_preview()
        frame = self.cam.stream.frame
        self.cam.shoot()
        self.shots += 1
        self.last_shot = frame

    def preview(self):
        """The picture just taken (JPEG), once the camera has it ready (~2 s after the shutter)."""
        start = time.monotonic()
        end = start + PREVIEW_TIMEOUT_S
        while self.on and time.monotonic() < end:
            jpg = self.cam.capture_preview()
            if jpg and jpg != self._preview:
                ui.debug(f"photo preview ready after {time.monotonic() - start:.1f}s ({len(jpg)}B)")
                return jpg
            time.sleep(0.1)
        raise RuntimeError("The camera sent no picture. It may not have been able to focus.")

    def controls(self):
        if not self.on:
            raise RuntimeError("Live view is not running")
        return controls.read(self.cam)

    def choose(self, setting, value):
        if not self.on:
            raise RuntimeError("Live view is not running")
        controls.choose(self.cam, setting, value)
        return controls.read(self.cam)

    def exposure(self):
        if not self.on:
            raise RuntimeError("Live view is not running")
        return exposure.read(self.cam)

    def step(self, setting, delta):
        if not self.on:
            raise RuntimeError("Live view is not running")
        return exposure.step(self.cam, setting, delta)

    def stop(self):
        cam, self.cam = self.cam, None
        if cam:
            cam.close()
