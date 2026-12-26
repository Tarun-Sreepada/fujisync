"""Wake the camera's Wi-Fi over BLE, then join it with the OS's network tools."""
import asyncio
from dataclasses import dataclass

from bleak import BleakClient
from bleak.exc import BleakError

from fujisync import ui
from fujisync.bluetooth import join as netjoin, store, uuids
from fujisync.bluetooth.pairing import authenticate, read_text
from fujisync.bluetooth.scan import find_camera

WIFI_UP, WIFI_BUSY = 1, 0
RETRY_WAIT_S = 2


@dataclass
class CameraAP:
    ssid: str
    password: str | None


async def wake(pairing=None, attempts=3):
    """Ask the paired camera to start its access point. Returns its SSID/password.
    The camera sometimes drops the first Bluetooth connection, so try a few times."""
    pairing = pairing or store.require()
    for left in reversed(range(attempts)):
        try:
            return await _wake_once(pairing)
        except (BleakError, TimeoutError) as e:
            ui.debug(f"bluetooth: {e!r}")
            if left:
                ui.say("The camera dropped the Bluetooth connection; trying again...")
                await asyncio.sleep(RETRY_WAIT_S)
    raise SystemExit("The camera keeps dropping the Bluetooth connection. Unplug its USB cable and turn it "
                     "off and on. If that doesn't help, pair again: its settings may have been reset.")


async def _wake_once(pairing):
    dev, _ = await find_camera(address=pairing.address, timeout=20)
    if not dev:
        raise SystemExit("Camera not found. Is it on, with Bluetooth enabled?")
    async with BleakClient(dev, timeout=30) as client:
        await _try_authenticate(client, pairing.token)
        status = asyncio.Queue()
        await client.start_notify(uuids.WIFI_STATUS, lambda _c, d: status.put_nowait(bytes(d)))
        ap = CameraAP(await read_text(client, uuids.WIFI_SSID), None)
        ui.say(f"Camera Wi-Fi: {ap.ssid}. Asking the camera to turn it on...")
        await client.write_gatt_char(uuids.WIFI_TRIGGER, bytes([0x04, 0x00]), response=True)
        ap.password = await _read_password(client)
        await _wait_until_up(status)
    return ap


async def _try_authenticate(client, token):
    # The X-T30 II refuses the token once paired and lets the paired client straight in.
    try:
        await authenticate(client, token)
    except Exception:
        pass


async def _read_password(client):
    has_it = any(ch.uuid == uuids.WIFI_PASSWORD for s in client.services for ch in s.characteristics)
    return (await read_text(client, uuids.WIFI_PASSWORD) or None) if has_it else None


async def _wait_until_up(status, timeout=30):
    try:
        while True:
            data = await asyncio.wait_for(status.get(), timeout)
            if data and data[0] == WIFI_UP:
                return
            if data and data[0] == WIFI_BUSY:
                raise SystemExit("Camera is busy and refused to start Wi-Fi. "
                                 "Leave menus/playback and try again.")
    except asyncio.TimeoutError:
        ui.say("No Wi-Fi status from the camera; trying to join anyway.")


def join(ap, attempts=10):
    ui.say(f"Joining {ap.ssid} ...")
    netjoin.join(ap, attempts)


def wake_and_join():
    join(asyncio.run(wake()))
