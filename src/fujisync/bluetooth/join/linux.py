"""Linux: NetworkManager (nmcli) profile with a static IP that never takes the default route.

`nmcli con up` returns only once the address is applied, so no extra waiting is needed.
Each attempt takes a fresh random address, and duplicate address detection makes a
collision fail that attempt instead of silently leaving two hosts on one IP.
"""
import subprocess
import time

from fujisync import ui
from fujisync.bluetooth.join.net import CAMERA_NET, random_static_ip
from fujisync.system import require_tool

DAD_TIMEOUT_MS = "1000"


def join(ap, attempts):
    require_tool("nmcli", "Install NetworkManager.")
    _ensure_profile(ap)
    last = ""
    for _ in range(attempts):
        ip = f"{random_static_ip()}/{CAMERA_NET.prefixlen}"
        subprocess.run(["nmcli", "con", "modify", ap.ssid, "ipv4.addresses", ip], capture_output=True)
        subprocess.run(["nmcli", "dev", "wifi", "rescan"], capture_output=True)
        time.sleep(2)
        r = subprocess.run(["nmcli", "con", "up", ap.ssid], capture_output=True, text=True)
        if r.returncode == 0:
            ui.say(f"Wi-Fi connected as {ip}.")
            return
        last = (r.stderr or r.stdout).strip()
    raise SystemExit(f"Could not join {ap.ssid}: {last}")


def _ensure_profile(ap):
    names = subprocess.run(["nmcli", "-t", "-f", "NAME", "con", "show"],
                           capture_output=True, text=True).stdout.splitlines()
    if ap.ssid in names:
        # Profiles from older versions lack DAD; the address is set per attempt in join().
        subprocess.run(["nmcli", "con", "modify", ap.ssid, "ipv4.dad-timeout", DAD_TIMEOUT_MS],
                       capture_output=True)
        return
    cmd = ["nmcli", "con", "add", "type", "wifi", "con-name", ap.ssid, "ssid", ap.ssid,
           "ipv4.method", "manual", "ipv4.addresses", f"{random_static_ip()}/{CAMERA_NET.prefixlen}",
           "ipv4.dad-timeout", DAD_TIMEOUT_MS, "ipv4.never-default", "yes",
           "ipv6.method", "disabled", "connection.autoconnect", "no"]
    if ap.password:
        cmd += ["wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", ap.password]
    subprocess.run(cmd, capture_output=True, check=True)
