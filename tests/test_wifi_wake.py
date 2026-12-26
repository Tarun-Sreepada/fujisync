"""Waking the camera's Wi-Fi survives a dropped Bluetooth connection."""
import asyncio

import pytest
from bleak.exc import BleakError

from fujisync.bluetooth import wifi


def wake_with(monkeypatch, failures):
    calls = []

    async def once(pairing):
        calls.append(pairing)
        if len(calls) <= failures:
            raise BleakError("Not connected")
        return "ap"

    monkeypatch.setattr(wifi, "_wake_once", once)
    monkeypatch.setattr(wifi, "RETRY_WAIT_S", 0)
    return calls, lambda: asyncio.run(wifi.wake("pairing"))


def test_retries_after_a_drop(monkeypatch):
    calls, wake = wake_with(monkeypatch, failures=2)
    assert wake() == "ap" and len(calls) == 3


def test_gives_up_with_advice(monkeypatch):
    calls, wake = wake_with(monkeypatch, failures=9)
    with pytest.raises(SystemExit, match="USB cable"):
        wake()
    assert len(calls) == 3
