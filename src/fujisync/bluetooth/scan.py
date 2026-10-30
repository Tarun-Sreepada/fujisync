"""Finding the camera, and keeping BlueZ out of stuck states."""
import asyncio
import shutil
import subprocess

from bleak import BleakScanner

from fujisync import ui
from fujisync.system import LINUX, OS
from fujisync.bluetooth.uuids import ADV_TYPE_TOKEN, FUJI_COMPANY_ID


def reset_bluez(address):
    """Clear a stuck Pair/Connect in BlueZ; otherwise every Connect fails with InProgress.

    Only BlueZ (Linux) gets stuck this way; CoreBluetooth and WinRT need no reset.
    """
    if OS != LINUX or not shutil.which("busctl"):
        return
    path = "/org/bluez/hci0/dev_" + address.upper().replace(":", "_")
    for method in ("CancelPairing", "Disconnect"):
        subprocess.run(["busctl", "call", "org.bluez", path, "org.bluez.Device1", method],
                       capture_output=True)


def advertised_token(adv):
    """The 4-byte pairing token a camera in pairing mode puts in its advertisement."""
    mfg = adv.manufacturer_data.get(FUJI_COMPANY_ID)
    if mfg and len(mfg) >= 5 and mfg[0] == ADV_TYPE_TOKEN:
        return mfg[1:5].hex()
    return None


async def find_camera(address=None, want_token=False, timeout=15):
    """Scan for a Fuji camera. Returns (device, token or None), or (None, None)."""
    if address:
        reset_bluez(address)
    ui.say("Scanning for the camera over Bluetooth...")
    found = asyncio.get_running_loop().create_future()

    def on_advert(dev, adv):
        if found.done():
            return
        if address and dev.address.upper() != address.upper():
            return
        if not address and FUJI_COMPANY_ID not in adv.manufacturer_data:
            return
        token = advertised_token(adv)
        if want_token and not token:
            return
        found.set_result((dev, adv.local_name or dev.name or "camera", token))

    async with BleakScanner(on_advert):
        try:
            dev, name, token = await asyncio.wait_for(found, timeout)
        except asyncio.TimeoutError:
            return None, None
    reset_bluez(dev.address)
    ui.say(f"Found {name} ({dev.address})")
    return dev, token
