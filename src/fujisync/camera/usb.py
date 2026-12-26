"""USB side (macOS): PTP over the camera's USB data mode, through Apple's ImageCaptureCore.

ImageCaptureCore owns the USB device and the PTP session; we pass raw PTP commands through it.
Photos (camera in its plain USB file mode): list the card with GetObjectHandles, then the same
object info / thumbnail / partial-read calls the Wi-Fi transfer code uses, so sync and download
work unchanged, RAF files included (Wi-Fi only offers JPEGs).

Live view (verified on X-T30 II 2.04, connection mode X WEBCAM / USB tether): hand control to
the PC (PriorityMode = 2), InitiateOpenCapture once, then GetObject on the live-view handle for
each frame, then release it with DeleteObject on that same handle (as Fujifilm's X Webcam does).
The handle is the camera's live-view buffer, not a photo on the card; until it's released the
camera keeps returning the same frame. Without the priority switch it answers DeviceBusy.

All calls must come from the main thread: ImageCaptureCore delivers replies on its run loop,
which we pump while waiting. MainThread lets other threads (the web server) queue work there.
"""
import queue
import re
import struct
import subprocess
import sys
import time

from fujisync import ui
from fujisync.camera import codes as c
from fujisync.camera.protocol import PTPError, pack_container, parse_object_info

FUJI_VENDOR_ID = 0x04CB
LIVEVIEW_HANDLE = 0x80000001

# Live-view settings (D174 size, D173 quality), as the X-T30 II reports them in X WEBCAM mode.
LIVEVIEW_SIZES = {"1024": 1, "640": 2, "320": 3}       # width -> value (4:3 frames)
LIVEVIEW_QUALITIES = {"fine": 1, "basic": 3}           # 2 is refused


def plugged_in():
    """Is a Fujifilm camera on the USB bus? Only looks at the bus, so it's quick (~30 ms), works
    from any thread and doesn't disturb the camera."""
    if sys.platform != "darwin":
        return False
    try:
        out = subprocess.run(["/usr/sbin/ioreg", "-r", "-c", "IOUSBHostDevice", "-d", "1", "-l", "-w0"],
                             capture_output=True, text=True, errors="replace", timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return re.search(rf'"idVendor" = {FUJI_VENDOR_ID}\b', out) is not None


def _pump_once(seconds=0.001):
    from Foundation import NSDate, NSDefaultRunLoopMode, NSRunLoop
    NSRunLoop.currentRunLoop().runMode_beforeDate_(
        NSDefaultRunLoopMode, NSDate.dateWithTimeIntervalSinceNow_(seconds)
    )


def _pump(done, timeout, what):
    end = time.monotonic() + timeout
    while not done():
        if time.monotonic() > end:
            raise TimeoutError(f"timed out waiting for {what}")
        _pump_once(0.001)


_DELEGATE = None
_BROWSER = None  # (browser, delegate): one per process, since a second browser isn't told
                 # about a camera an earlier one already found


def _delegate_class():
    """Defined once per process: Objective-C classes can't be registered twice."""
    global _DELEGATE
    if _DELEGATE is None:
        _DELEGATE = _make_delegate_class()
    return _DELEGATE


def _make_delegate_class():
    import objc
    from Foundation import NSObject

    class Delegate(NSObject):
        def init(self):
            self = objc.super(Delegate, self).init()
            self.cameras, self.ready, self.opened, self.closed, self.error, self.removed = [], False, False, False, None, False
            self.events = []  # raw PTP event containers, newest last
            return self

        # ICDeviceBrowserDelegate
        def deviceBrowser_didAddDevice_moreComing_(self, browser, device, more):
            self.cameras.append(device)

        def deviceBrowser_didRemoveDevice_moreGoing_(self, browser, device, more):
            if device in self.cameras:
                self.cameras.remove(device)
            self.removed = True

        # ICDeviceDelegate / ICCameraDeviceDelegate
        def device_didOpenSessionWithError_(self, device, error):
            self.opened, self.error = error is None, error

        def deviceDidBecomeReady_(self, device):
            self.ready = True

        def device_didCloseSessionWithError_(self, device, error):
            self.closed = True

        def didRemoveDevice_(self, device):
            self.removed = True

        def cameraDevice_didAddItems_(self, camera, items):
            pass

        def cameraDevice_didRemoveItems_(self, camera, items):
            pass

        def cameraDevice_didReceivePTPEvent_(self, camera, event):
            self.events.append(bytes(event))

    return Delegate


class UsbCamera:
    """A Fuji camera in USB data mode. Same transact() shape as the Wi-Fi FujiCamera."""

    def __init__(self):
        import ImageCaptureCore as icc
        self._icc = icc
        self.delegate = None
        self.device = None
        self.tid = 1
        self.cam_name = "?"
        self.capturing = False
        self.pc_control = False
        self.handles = []

    # ---- connection ----
    def connect(self, timeout=15):
        self.delegate = self._browse()
        d = self.delegate
        d.ready, d.opened, d.closed, d.error, d.removed = False, False, False, None, False
        ui.say("Looking for the camera on USB ...")
        _pump(self._find, timeout, "a Fujifilm camera on USB (is it on, in USB data mode?)")
        self.cam_name = self.device.name()
        self.device.setDelegate_(self.delegate)
        self.device.requestOpenSession()
        _pump(lambda: self.delegate.opened or self.delegate.error, timeout, "the camera session")
        if not self.delegate.opened:
            raise ConnectionError(f"couldn't open the camera: {self.delegate.error}")
        _pump(lambda: self.delegate.ready, timeout, "the camera to become ready")
        ui.say(f"Connected to {self.cam_name} over USB")

    def _browse(self):
        """Start the process-wide device browser on first use; returns its delegate."""
        global _BROWSER
        if _BROWSER is None:
            icc = self._icc
            self._authorize()
            delegate = _delegate_class().alloc().init()
            browser = icc.ICDeviceBrowser.alloc().init()
            browser.setDelegate_(delegate)
            browser.setBrowsedDeviceTypeMask_(icc.ICDeviceTypeMaskCamera | icc.ICDeviceLocationTypeMaskLocal)
            browser.start()
            _BROWSER = browser, delegate
        return _BROWSER[1]

    def _authorize(self):
        icc = self._icc
        browser = icc.ICDeviceBrowser.alloc().init()
        if not hasattr(browser, "requestControlAuthorizationWithCompletion_"):
            return
        status = []
        browser.requestControlAuthorizationWithCompletion_(lambda s: status.append(s))
        _pump(lambda: status, 60, "permission to control the camera")
        if status[0] != getattr(icc, "ICAuthorizationStatusAuthorized", status[0]):
            raise PermissionError("camera control was denied; allow it in System Settings > Privacy & Security")

    def _find(self):
        for dev in self.delegate.cameras:
            vendor = dev.usbVendorID() if hasattr(dev, "usbVendorID") else 0
            if vendor == FUJI_VENDOR_ID or "fuji" in str(dev.name()).lower():
                self.device = dev
                return True
        return False

    # ---- transport ----
    def transact(self, op, params=(), data=None, timeout=10):
        """One PTP operation through ImageCaptureCore. Returns the data the camera sent back."""
        from Foundation import NSData
        cmd = pack_container(c.TYPE_CMD, op, self.tid, struct.pack(f"<{len(params)}I", *params))
        out = NSData.dataWithBytes_length_(data, len(data)) if data else None
        result = []
        self.device.requestSendPTPCommand_outData_completion_(
            NSData.dataWithBytes_length_(cmd, len(cmd)), out,
            lambda data_in, response, error: result.append((data_in, response, error)))
        _pump(lambda: result or self.delegate.removed, timeout, f"op 0x{op:04X}")
        if not result:
            raise ConnectionError("camera was unplugged")
        self.tid += 1
        data_in, response, error = result[0]
        if error is not None:
            raise ConnectionError(f"op 0x{op:04X}: {error}")
        response, data_in = bytes(response or b""), bytes(data_in or b"")
        code = struct.unpack_from("<H", response, 6)[0] if len(response) >= 8 else c.RC_OK
        ui.debug(f"usb op {op:04X} {[hex(p) for p in params]} -> {code:04X} ({len(data_in)}B)")
        if code != c.RC_OK:
            raise PTPError(op, code)
        return data_in

    # ---- photos (same shape as FujiCamera, for camera.transfer) ----
    def load_objects(self):
        """List the card. Folders are skipped; everything else (JPEG, RAF, HEIF, MOV) is kept."""
        d = self.transact(c.OC_GET_OBJECT_HANDLES, [0xFFFFFFFF, 0, 0], timeout=30)
        n = struct.unpack_from("<I", d)[0]
        handles = struct.unpack_from(f"<{n}I", d, 4)
        # In X WEBCAM mode the card reads as empty (or as just the live-view buffer).
        if handles == (LIVEVIEW_HANDLE,) or (not handles and c.DPC_PRIORITY_MODE in self.properties()):
            raise RuntimeError("the camera is in X WEBCAM mode, which doesn't show the card; "
                               "set Connection Mode to its plain USB (card reader) mode for photos")
        self.handles = []
        for h in handles:
            if h != LIVEVIEW_HANDLE and self.object_info(h).format != c.FORMAT_FOLDER:
                self.handles.append(h)
        ui.say(f"{self.num_objects} file(s) on the card")

    @property
    def num_objects(self):
        return len(self.handles)

    def object_info(self, handle):
        return parse_object_info(handle, self.transact(c.OC_GET_OBJECT_INFO, [handle]))

    def objects(self):
        for handle in self.handles:
            yield self.object_info(handle)

    def thumbnail(self, handle):
        return self.transact(c.OC_GET_THUMB, [handle], timeout=20)

    def read_partial(self, handle, offset, length):
        return self.transact(c.OC_GET_PARTIAL_OBJECT, [handle, offset, length], timeout=30)

    def set_full_size_mode(self, on):
        """Over USB the camera always reports and sends the real file; nothing to switch."""

    # ---- live view ----
    def start_live(self):
        try:
            self.transact(c.OC_INITIATE_OPEN_CAPTURE, [0, 0])
        except PTPError as e:
            if c.OC_INITIATE_OPEN_CAPTURE not in self.operations():
                raise RuntimeError("camera offers no live view over USB; set Connection Mode to "
                                   "X WEBCAM or USB tether shooting") from e
            raise
        self.capturing = True

    def stop_live(self):
        if self.capturing:
            self.capturing = False
            self.transact(c.OC_TERMINATE_OPEN_CAPTURE, [0], timeout=3)

    def take_control(self, timeout=10):
        """Hand control to the PC; live view stays DeviceBusy until we do.

        It also answers DeviceBusy while a capture session from an earlier run is still open
        (one that didn't close cleanly), or for a few seconds after power-on: end any such
        session, then retry.
        """
        end = time.monotonic() + timeout
        while True:
            try:
                res = self.transact(c.OC_SET_PROP, [c.DPC_PRIORITY_MODE], struct.pack("<H", c.PRIORITY_PC))
                self.pc_control = True
                return res
            except PTPError as e:
                if e.code != c.RC_DEVICE_BUSY or time.monotonic() > end:
                    raise
            try:
                self.transact(c.OC_TERMINATE_OPEN_CAPTURE, [0], timeout=3)
            except PTPError:
                time.sleep(0.5)

    def release_control(self, timeout=2):
        """Hand control back to the camera so its screen and dials wake up."""
        if not self.pc_control:
            return
        self.pc_control = False
        end = time.monotonic() + timeout
        while True:
            try:
                self.transact(c.OC_SET_PROP, [c.DPC_PRIORITY_MODE], struct.pack("<H", c.PRIORITY_CAMERA), timeout=3)
                return
            except PTPError as e:
                if e.code != c.RC_DEVICE_BUSY or time.monotonic() > end:
                    raise
                time.sleep(0.1)

    def _device_info(self):
        """(operations, events, properties): the code lists at the start of GetDeviceInfo."""
        d = self.transact(c.OC_GET_DEVICE_INFO)
        off = 8 + 1 + d[8] * 2 + 2  # std version, vendor ext id/version, ext description, functional mode
        lists = []
        for _ in range(3):
            n = struct.unpack_from("<I", d, off)[0]
            lists.append(set(struct.unpack_from(f"<{n}H", d, off + 4)))
            off += 4 + 2 * n
        return lists

    def operations(self):
        return self._device_info()[0]

    def properties(self):
        """The property codes offered in the camera's current Connection Mode."""
        return self._device_info()[2]

    def set_liveview(self, size="1024", quality="fine"):
        """Live-view frame size and JPEG quality; takes effect on the next start_live()."""
        self.transact(c.OC_SET_PROP, [c.DPC_LIVEVIEW_SIZE], struct.pack("<H", LIVEVIEW_SIZES[size]))
        self.transact(c.OC_SET_PROP, [c.DPC_LIVEVIEW_QUALITY], struct.pack("<H", LIVEVIEW_QUALITIES[quality]))

    def battery(self):
        """Battery percent, or None. D36B is a UTF-16 list like "95,0,0,0" (body, then grips)."""
        try:
            d = self.transact(c.OC_GET_PROP, [c.DPC_BATTERY_INFO])
        except PTPError:
            return None
        text = d[1:].decode("utf-16-le", "replace").rstrip("\0")
        first = text.split(",")[0].strip()
        return int(first) if first.isdigit() else None

    def frame(self, timeout=5):
        """The next live-view JPEG. The buffer reads as InvalidObjectHandle until the camera has
        a new frame (right after start_live, or when asked faster than it shoots), so wait for it;
        releasing it afterwards lets the camera fill it again."""
        end = time.monotonic() + timeout
        while True:
            try:
                jpg = self.transact(c.OC_GET_OBJECT, [LIVEVIEW_HANDLE], timeout=timeout)
                break
            except PTPError as e:
                if e.code != c.RC_INVALID_OBJECT_HANDLE or time.monotonic() > end:
                    raise
                time.sleep(0.005)
        self.transact(c.OC_DELETE_OBJECT, [LIVEVIEW_HANDLE, 0], timeout=timeout)
        return jpg

    # ---- teardown ----
    def _close_session(self, timeout=3):
        if (not self.device or not self.delegate or not self.delegate.opened
                or self.delegate.removed or self.delegate.closed):
            return
        self.delegate.closed = False
        self.device.requestCloseSession()
        _pump(lambda: self.delegate.closed or self.delegate.removed, timeout, "the camera session to close")

    def close(self):
        if not (self.delegate and self.delegate.removed):
            for step in (self.stop_live, self.release_control, self._close_session):
                try:
                    step()
                except Exception as e:
                    ui.debug(f"usb close: {e}")
        self.capturing = False
        self.pc_control = False
        self.device = None


class MainThread:
    """Runs queued calls on the main thread, pumping its run loop in between.

    The main thread sits in run(); other threads use call(fn) and get fn's result (or exception).
    `idle`, if set, runs between calls (the live-view frame loop) and should return quickly.
    """

    def __init__(self):
        self._jobs = queue.Queue()
        self.idle = None

    def call(self, fn, timeout=60):
        done = queue.Queue(maxsize=1)
        self._jobs.put((fn, done))
        ok, value = done.get(timeout=timeout)
        if not ok:
            raise value
        return value

    def run(self, should_stop):
        while not should_stop():
            try:
                fn, done = self._jobs.get(timeout=0 if self.idle else 0.02)
            except queue.Empty:
                if self.idle:
                    self._run_idle()
                else:
                    _pump_once(0.01)
                continue
            try:
                done.put((True, fn()))
            except BaseException as e:
                done.put((False, e))

    def _run_idle(self):
        try:
            self.idle()
        except Exception as e:
            ui.debug(f"usb idle: {e}")
            self.idle = None
