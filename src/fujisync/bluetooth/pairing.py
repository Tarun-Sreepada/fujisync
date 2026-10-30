"""Pairing: write the advertised token + our name, then subscribe so the camera commits it."""
import asyncio

from bleak import BleakClient
from bleak.exc import BleakCharacteristicNotFoundError

from fujisync import settings, ui
from fujisync.bluetooth import store, uuids
from fujisync.bluetooth.scan import find_camera

STAY_CONNECTED_S = 20


async def read_text(client, uuid):
    return bytes(await client.read_gatt_char(uuid)).split(b"\0")[0].decode("utf-8", "replace")


async def read_text_optional(client, uuid, default=""):
    """read_text, or default when the OS hides the characteristic (macOS hides Generic Access, 2a00)."""
    try:
        return await read_text(client, uuid)
    except BleakCharacteristicNotFoundError:
        return default


async def authenticate(client, token_hex):
    await client.write_gatt_char(uuids.PAIR_TOKEN, bytes.fromhex(token_hex), response=True)
    await client.write_gatt_char(uuids.CLIENT_NAME, settings.client_name().encode(), response=True)


async def pair():
    dev, token = await find_camera(want_token=True, timeout=30)
    if not dev:
        raise SystemExit("No camera in pairing mode found. Camera: MENU > Network/USB Setting > "
                         "Bluetooth Settings > Pairing Registration.")
    ui.say(f"Connecting (token {token})...")
    async with BleakClient(dev, timeout=30) as client:
        try:
            await authenticate(client, token)
        except Exception as e:
            raise SystemExit(f"Camera rejected pairing: {e}")
        # The camera stores the pairing the moment it accepts the token; save ours too.
        store.save(store.Pairing(dev.address, token))
        ui.say("Token accepted. Finishing registration...")
        pairing = store.Pairing(dev.address, token,
                                await read_text_optional(client, uuids.DEVICE_NAME, dev.name or ""),
                                await read_text_optional(client, uuids.FIRMWARE_VERSION))
        await _subscribe_all(client)
        store.save(pairing)
        ui.say(f"Paired with {pairing.name} (firmware {pairing.firmware}).")
        ui.say(f"Staying connected {STAY_CONNECTED_S}s; press OK on the camera if it asks.")
        await asyncio.sleep(STAY_CONNECTED_S)
    return pairing


async def _subscribe_all(client):
    def on_notify(char, data):
        ui.debug(f"camera: {char.uuid[:8]} = {bytes(data).hex()}")

    for uuid in uuids.PAIRING_SUBSCRIPTIONS:
        try:
            await client.start_notify(uuid, on_notify)
        except Exception as e:
            ui.say(f"  (could not subscribe {uuid[:8]}: {e})")
