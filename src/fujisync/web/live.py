"""The open live-view session (remote mode), shared by the stream, shoot and stop routes."""
import threading
import time

from fujisync import actions
from fujisync.camera import exposure


class LiveSession:
    transport = "wifi"

    def __init__(self):
        self.cam = None
        self.shots = 0
        self.last_shot = None  # live-view frame at the moment of the last shutter press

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
        frame = self.cam.stream.frame
        self.cam.shoot()
        self.shots += 1
        self.last_shot = frame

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
