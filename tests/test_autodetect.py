"""Picking USB or Wi-Fi without being told."""
import subprocess
from types import SimpleNamespace

import pytest

from fujisync import actions, cli
from fujisync.camera import usb
from fujisync.web.autolive import AutoLiveSession


@pytest.fixture(autouse=True)
def reset():
    yield
    actions.configure()


@pytest.mark.parametrize("out, found", [
    ('  "idVendor" = 1227\n', True),
    ('  "idVendor" = 12270\n', False),
    ("", False),
])
def test_plugged_in_reads_the_usb_bus(monkeypatch, out, found):
    monkeypatch.setattr(usb.sys, "platform", "darwin")
    monkeypatch.setattr(usb.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=out))
    assert usb.plugged_in() is found


def test_plugged_in_survives_a_failing_tool(monkeypatch):
    def fail(*a, **k):
        raise subprocess.TimeoutExpired("ioreg", 5)
    monkeypatch.setattr(usb.sys, "platform", "darwin")
    monkeypatch.setattr(usb.subprocess, "run", fail)
    assert usb.plugged_in() is False


def test_never_usb_off_macos(monkeypatch):
    monkeypatch.setattr(usb.sys, "platform", "linux")
    assert usb.plugged_in() is False


@pytest.mark.parametrize("plugged", [True, False])
def test_detects_unless_forced(monkeypatch, plugged):
    monkeypatch.setattr(usb, "plugged_in", lambda: plugged)
    actions.configure()
    assert actions.use_usb() is plugged
    actions.configure("usb")
    assert actions.use_usb() is True
    actions.configure("wifi")
    assert actions.use_usb() is False


@pytest.mark.parametrize("flags, want", [([], None), (["--usb"], "usb"), (["--wifi"], "wifi")])
@pytest.mark.parametrize("cmd", ["app", "webcam", "sync", "list", "download"])
def test_cli_flags(cmd, flags, want):
    assert cli.build_parser().parse_args([cmd, *flags]).transport == want


class FakeSession:
    def __init__(self, transport):
        self.transport, self.on, self.stopped = transport, False, False

    def start(self):
        self.on = True

    def stop(self):
        self.on, self.stopped = False, True


def test_live_view_follows_the_cable_but_never_switches_while_running():
    plugged = True
    wifi, cable = FakeSession("wifi"), FakeSession("usb")
    live = AutoLiveSession(wifi, cable, lambda: plugged)
    assert live.transport == "usb"
    plugged = False
    assert live.transport == "wifi"
    live.start()
    plugged = True
    assert wifi.on and live.transport == "wifi"
    live.stop()
    assert wifi.stopped and cable.stopped and live.transport == "usb"


@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP"])
def test_being_killed_cleans_up_like_ctrl_c(monkeypatch, name):
    import signal
    if not hasattr(signal, name):
        pytest.skip(f"no {name} here")
    sig, cleaned = getattr(signal, name), []
    before = {n: signal.getsignal(getattr(signal, n)) for n in ("SIGTERM", "SIGHUP") if hasattr(signal, n)}

    def command(args):
        try:
            signal.raise_signal(sig)
        finally:
            cleaned.append(True)

    monkeypatch.setattr(cli, "cmd_wifi", command)
    try:
        cli.main(["wifi"])
    finally:
        for n, handler in before.items():
            signal.signal(getattr(signal, n), handler)
    assert cleaned == [True]
