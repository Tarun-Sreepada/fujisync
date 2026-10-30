"""GATT characteristics we use (X-T30 II, firmware 2.04)."""

FUJI_COMPANY_ID = 0x04D8
ADV_TYPE_TOKEN = 0x02

PAIR_TOKEN = "aba356eb-9633-4e60-b73f-f52516dbd671"     # handle 0x4042
CLIENT_NAME = "85b9163e-62d1-49ff-a6f5-054b4630d4a1"    # handle 0x4012
WIFI_SSID = "bf6dc9cf-3606-4ec9-a4c8-d77576e93ea4"
WIFI_PASSWORD = "e809256a-915c-4967-92e8-53b7d4cad213"  # absent on the X-T30 II (open AP)
WIFI_TRIGGER = "600655e6-3637-42f1-8fb2-44efc5c63b13"   # write 04 00 to start the AP
WIFI_STATUS = "a68e3f66-0fcc-4395-8d4c-aa980b5877fa"    # indicate: 1 = up, 0 = busy
DEVICE_NAME = "00002a00-0000-1000-8000-00805f9b34fb"
FIRMWARE_VERSION = "00002a26-0000-1000-8000-00805f9b34fb"

# Subscribing to GEOTAG_UPDATE is what makes the camera commit a new pairing
# (firmware: CCCD 0x5043 -> event 7 at 0x02478A50). The rest mirror libfuji.
GEOTAG_UPDATE = "ad06c7b7-f41a-46f4-a29a-712055319122"
PAIRING_SUBSCRIPTIONS = [
    WIFI_SSID,
    WIFI_STATUS,
    "bd17ba04-b76b-4892-a545-b73ba1f74dae",  # IND2
    "f9150137-5d40-4801-a8dc-f7fc5b01da50",  # NOT1 (time request; never answered)
    GEOTAG_UPDATE,                           # location request; never answered
    "049ec406-ef75-4205-a390-08fe209c51f0",  # IND3
]
