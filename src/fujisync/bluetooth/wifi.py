"""Wake the camera's Wi-Fi over BLE, then join it with NetworkManager."""
import asyncio
import subprocess
import time
from dataclasses import dataclass

from bleak import BleakClient

from fujisync import ui
from fujisync.config import LAPTOP_IP_ON_CAMERA_NET
from fujisync.bluetooth import store, uuids
from fujisync.bluetooth.pairing import authenticate, read_text
from fujisync.bluetooth.scan import find_camera

WIFI_UP, WIFI_BUSY = 1, 0


@dataclass
class CameraAP:
    ssid: str
    password: str | None


async def wake(pairing=None):
    """Ask the paired camera to start its access point. Returns its SSID/password."""
    pairing = pairing or store.require()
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
    """Join with a static IP (the camera's DHCP never answers) that never takes the default route."""
    ui.say(f"Joining {ap.ssid} ...")
    _ensure_profile(ap)
    last = ""
    for _ in range(attempts):
        subprocess.run(["nmcli", "dev", "wifi", "rescan"], capture_output=True)
        time.sleep(2)
        r = subprocess.run(["nmcli", "con", "up", ap.ssid], capture_output=True, text=True)
        if r.returncode == 0:
            ui.say("Wi-Fi connected.")
            return
        last = (r.stderr or r.stdout).strip()
    raise SystemExit(f"Could not join {ap.ssid}: {last}")


def _ensure_profile(ap):
    names = subprocess.run(["nmcli", "-t", "-f", "NAME", "con", "show"],
                           capture_output=True, text=True).stdout.splitlines()
    if ap.ssid in names:
        return
    cmd = ["nmcli", "con", "add", "type", "wifi", "con-name", ap.ssid, "ssid", ap.ssid,
           "ipv4.method", "manual", "ipv4.addresses", LAPTOP_IP_ON_CAMERA_NET,
           "ipv4.never-default", "yes", "ipv6.method", "disabled", "connection.autoconnect", "no"]
    if ap.password:
        cmd += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", ap.password]
    subprocess.run(cmd, capture_output=True, check=True)


def wake_and_join():
    join(asyncio.run(wake()))
