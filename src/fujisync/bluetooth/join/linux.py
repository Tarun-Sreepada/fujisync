"""Linux: NetworkManager (nmcli) profile with a static IP that never takes the default route."""
import subprocess
import time

from fujisync import ui
from fujisync.config import LAPTOP_IP_ON_CAMERA_NET
from fujisync.system import require_tool


def join(ap, attempts):
    require_tool("nmcli", "Install NetworkManager.")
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
