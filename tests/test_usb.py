import struct
from types import SimpleNamespace

from fujisync.camera import codes as c
from fujisync.camera import usb
from fujisync.camera.protocol import PTPError


class FakeDevice:
    def __init__(self, events, delegate, close_ticks=2):
        self.events = events
        self.delegate = delegate
        self.close_ticks = close_ticks
        self.close_calls = 0

    def requestCloseSession(self):
        self.close_calls += 1
        self.events.append(("requestCloseSession",))
        if self.close_ticks == 0:
            self.delegate.closed = True


def _make_camera(monkeypatch, opened=True, removed=False, closed=False, close_ticks=2, transact_impl=None):
    events = []
    delegate = SimpleNamespace(opened=opened, removed=removed, closed=closed)
    device = FakeDevice(events, delegate, close_ticks=close_ticks)

    cam = usb.UsbCamera.__new__(usb.UsbCamera)
    cam._icc = None
    cam.delegate = delegate
    cam.device = device
    cam.tid = 1
    cam.cam_name = "X-T30 II"
    cam.capturing = False
    cam.pc_control = False
    cam.handles = []

    pumps = []

    def fake_pump_once(seconds=0.001):
        pumps.append(seconds)
        if device.close_calls and not delegate.closed:
            if len([p for p in pumps if device.close_calls]) >= device.close_ticks:
                delegate.closed = True

    monkeypatch.setattr(usb, "_pump_once", fake_pump_once)

    def default_transact(op, params=(), data=None, timeout=10):
        events.append(("transact", op, list(params), data))
        return b""

    def fake_transact(op, params=(), data=None, timeout=10):
        if transact_impl is not None:
            return transact_impl(events, op, list(params), data, timeout)
        return default_transact(op, params, data, timeout)

    cam.transact = fake_transact
    return cam, device, delegate, events, pumps


def test_live_view_teardown_order(monkeypatch):
    cam, device, delegate, events, pumps = _make_camera(monkeypatch, close_ticks=2)

    cam.take_control()
    cam.start_live()
    events.clear()

    cam.close()

    assert events == [
        ("transact", c.OC_TERMINATE_OPEN_CAPTURE, [0], None),
        ("transact", c.OC_SET_PROP, [c.DPC_PRIORITY_MODE], struct.pack("<H", c.PRIORITY_CAMERA)),
        ("requestCloseSession",),
    ]
    assert delegate.closed is True
    assert len(pumps) >= 2
    assert cam.capturing is False
    assert cam.pc_control is False
    assert cam.device is None


def test_release_control_retries_on_device_busy(monkeypatch):
    monkeypatch.setattr(usb.time, "sleep", lambda _: None)
    attempts = 0

    def transact_impl(events, op, params, data, timeout):
        nonlocal attempts
        events.append(("transact", op, params, data))
        if op == c.OC_SET_PROP and params == [c.DPC_PRIORITY_MODE] and data == struct.pack("<H", c.PRIORITY_CAMERA):
            attempts += 1
            if attempts == 1:
                raise PTPError(op, c.RC_DEVICE_BUSY)
        return b""

    cam, device, delegate, events, _ = _make_camera(monkeypatch, transact_impl=transact_impl)
    cam.take_control()
    events.clear()

    cam.close()

    assert attempts == 2
    assert events == [
        ("transact", c.OC_SET_PROP, [c.DPC_PRIORITY_MODE], struct.pack("<H", c.PRIORITY_CAMERA)),
        ("transact", c.OC_SET_PROP, [c.DPC_PRIORITY_MODE], struct.pack("<H", c.PRIORITY_CAMERA)),
        ("requestCloseSession",),
    ]
    assert delegate.closed is True
    assert device.close_calls == 1


def test_plain_usb_teardown_skips_live_and_priority(monkeypatch):
    cam, device, delegate, events, pumps = _make_camera(monkeypatch, close_ticks=1)

    cam.close()

    assert events == [("requestCloseSession",)]
    assert delegate.closed is True
    assert device.close_calls == 1
    assert len(pumps) == 1


def test_close_when_removed_skips_ptp_and_session_close(monkeypatch):
    cam, device, _, events, pumps = _make_camera(monkeypatch, removed=True)
    cam.capturing = True
    cam.pc_control = True

    cam.close()

    assert events == []
    assert device.close_calls == 0
    assert pumps == []
    assert cam.capturing is False
    assert cam.pc_control is False
    assert cam.device is None


def test_close_when_unopened_does_not_call_request_close_or_pump(monkeypatch):
    cam, device, _, events, pumps = _make_camera(monkeypatch, opened=False)

    cam.close()

    assert events == []
    assert device.close_calls == 0
    assert pumps == []
    assert cam.device is None


def test_close_is_idempotent(monkeypatch):
    cam, device, delegate, events, _ = _make_camera(monkeypatch, close_ticks=1)
    cam.take_control()
    cam.start_live()
    events.clear()

    cam.close()
    first_events = list(events)
    cam.close()

    assert events == first_events
    assert delegate.closed is True
    assert device.close_calls == 1


def test_main_thread_run_pumps_when_idle(monkeypatch):
    pumps = []

    def fake_pump_once(seconds=0.001):
        pumps.append(seconds)

    monkeypatch.setattr(usb, "_pump_once", fake_pump_once)

    main = usb.MainThread()
    checks = 0

    def should_stop():
        nonlocal checks
        checks += 1
        return checks > 2

    main.run(should_stop)

    assert len(pumps) == 2
