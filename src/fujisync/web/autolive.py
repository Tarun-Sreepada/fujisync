"""Live view over whichever link is available: the USB cable if a camera is on it, else Wi-Fi."""


class AutoLiveSession:
    """Passes everything to the session in use. The choice is made afresh whenever live view is
    off, so plugging the cable in or out needs no restart."""

    def __init__(self, wifi, usb, use_usb):
        self._wifi, self._usb, self._use_usb = wifi, usb, use_usb

    @property
    def current(self):
        for session in (self._usb, self._wifi):
            if session.on:
                return session
        return self._usb if self._use_usb() else self._wifi

    def __getattr__(self, name):  # only for names not defined here
        return getattr(self.current, name)

    def stop(self):
        self._usb.stop()
        self._wifi.stop()
