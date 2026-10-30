"""Paths and network defaults. Everything configurable lives here.

Each setting can be overridden with an environment variable (handy for servers/Docker):
FUJISYNC_PHOTO_DIR, FUJISYNC_DATA_DIR, FUJISYNC_CACHE_DIR, FUJISYNC_CONFIG_DIR,
FUJISYNC_HOST, FUJISYNC_PORT, FUJISYNC_CLIENT_NAME.
"""
import os
from pathlib import Path

HOME = Path.home()


def _path(var, default):
    return Path(os.environ.get(var, default)).expanduser()


# Where photos are saved and where app state lives
PHOTO_DIR = _path("FUJISYNC_PHOTO_DIR", HOME / "Pictures" / "X-T30II")
DATA_DIR = _path("FUJISYNC_DATA_DIR", HOME / ".local" / "share" / "fujisync")
CACHE_DIR = _path("FUJISYNC_CACHE_DIR", HOME / ".cache" / "fujisync")
CONFIG_DIR = _path("FUJISYNC_CONFIG_DIR", HOME / ".config" / "fujisync")

PAIRING_FILE = CONFIG_DIR / "camera.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"  # choices made in the web app
LIBRARY_DB = DATA_DIR / "library.db"
LIBRARY_THUMBS = DATA_DIR / "thumbs"      # thumbnails extracted from downloaded files
CAMERA_INDEX = CACHE_DIR / "camera.json"  # what's on the card, from the last sync
CAMERA_THUMBS = CACHE_DIR / "thumbs"      # thumbnails fetched from the camera
REPORT_DIR = DATA_DIR / "report"          # exported stats (HTML / PNG)

# Camera access point (Fuji cameras always use these)
CAMERA_IP = "192.168.0.1"
CMD_PORT, EVENT_PORT, VIDEO_PORT = 55740, 55741, 55742
# The camera network; the laptop takes a random static host in it (see bluetooth/join/net.py)
LAPTOP_IP_ON_CAMERA_NET = "192.168.0.100/24"

# The name the camera shows for this device; the web app can change it (see settings.py)
CLIENT_NAME = os.environ.get("FUJISYNC_CLIENT_NAME", "fujisync")
CLIENT_NAME_MAX = 26  # the PTP/IP init request holds 26 UTF-16 characters

# Web app. Default is localhost only: the app has no login, so binding 0.0.0.0
# lets anyone on the network control the camera and read your photos.
WEB_HOST = os.environ.get("FUJISYNC_HOST", "127.0.0.1")
WEB_PORT = int(os.environ.get("FUJISYNC_PORT", "8765"))

PHOTO_EXTS = (".jpg", ".jpeg", ".raf")
