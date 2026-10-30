"""macOS: networksetup. Wi-Fi is one interface, so the Mac leaves its normal network while joined.

networksetup returns before the link is up, so we wait until the camera is actually routable.
If the camera's DHCP doesn't answer we take a random static address (a fixed one collides with
other devices that used it before), and put the Wi-Fi service back to DHCP when fujisync exits.
"""
import atexit
import ipaddress
import random
import re
import subprocess
import time

from fujisync import ui
from fujisync.config import CAMERA_IP, LAPTOP_IP_ON_CAMERA_NET
from fujisync.system import require_tool

DHCP_WAIT_S = 8
LINK_WAIT_S = 15


def join(ap, attempts):
    require_tool("networksetup")
    service, device = _wifi_port()
    _restore_dhcp(service)  # undo a static IP left by an earlier run
    _associate(ap, device, attempts)
    if _wait(lambda: _on_camera_net(_address(device)), DHCP_WAIT_S):
        ui.say(f"Got {_address(device)} from the camera.")
    else:
        ip = _static_ip()
        ui.say(f"No DHCP answer; using static {ip}.")
        # Manual IP, router from DHCP: the camera never answers, so no default route is added.
        _run(["networksetup", "-setmanualwithdhcprouter", service, ip])
        atexit.register(_restore_dhcp, service)
        if not _wait(lambda: _address(device) == ip, LINK_WAIT_S):
            raise SystemExit(f"macOS did not apply {ip} to {device}.")
    if not _wait(lambda: _routes_via(device), LINK_WAIT_S):
        raise SystemExit(f"Joined {ap.ssid} but {CAMERA_IP} is not reachable through {device}.")
    ui.say("Wi-Fi connected.")


def _associate(ap, device, attempts):
    last = ""
    for _ in range(attempts):
        cmd = ["networksetup", "-setairportnetwork", device, ap.ssid]
        if ap.password:
            cmd.append(ap.password)
        r = subprocess.run(cmd, capture_output=True, text=True)
        # networksetup exits 0 even on failure; it prints an error instead.
        last = (r.stderr or r.stdout).strip()
        if r.returncode == 0 and not last:
            return
        time.sleep(2)
    raise SystemExit(f"Could not join {ap.ssid}: {last}")


def _wifi_port():
    """(service name, device) of the Wi-Fi hardware port, e.g. ("Wi-Fi", "en0")."""
    out = _run(["networksetup", "-listallhardwareports"])
    for name, device in re.findall(r"Hardware Port: (.+)\nDevice: (\S+)", out):
        if name in ("Wi-Fi", "AirPort"):
            return name, device
    raise SystemExit("No Wi-Fi interface found.")


def _static_ip():
    net = ipaddress.ip_interface(LAPTOP_IP_ON_CAMERA_NET).network
    return str(net.network_address + random.randint(100, 250))


def _address(device):
    return subprocess.run(["ipconfig", "getifaddr", device], capture_output=True, text=True).stdout.strip()


def _on_camera_net(ip):
    net = ipaddress.ip_interface(LAPTOP_IP_ON_CAMERA_NET).network
    return bool(ip) and ipaddress.ip_address(ip) in net


def _routes_via(device):
    out = subprocess.run(["route", "-n", "get", CAMERA_IP], capture_output=True, text=True).stdout
    return f"interface: {device}" in out


def _wait(check, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.5)
    return False


def _restore_dhcp(service):
    subprocess.run(["networksetup", "-setdhcp", service], capture_output=True)


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"{' '.join(cmd[:2])} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout
