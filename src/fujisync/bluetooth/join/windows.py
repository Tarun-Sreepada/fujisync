"""Windows: netsh WLAN profile, then DHCP or a static IP with no gateway (so no default route).

Adapter, address and route lookups go through PowerShell's typed cmdlets rather than netsh's
text, which is translated on non-English Windows. A static IP needs an Administrator shell;
the adapter goes back to DHCP on exit only if it was on DHCP before.
"""
import atexit
import ctypes
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from fujisync import ui
from fujisync.bluetooth.join.net import (CAMERA_NET, DHCP_WAIT_S, LINK_WAIT_S, on_camera_net,
                                         random_static_ip, wait)
from fujisync.config import CAMERA_IP
from fujisync.system import require_tool

LOCATION_HINT = ("Windows blocks Wi-Fi commands without location access: Settings > Privacy & "
                 "security > Location > turn on Location services and 'Let desktop apps access "
                 "your location'.")

# autoSwitch=false: don't roam to a known network because the camera has no internet.
PROFILE = """<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
  <name>{name}</name>
  <SSIDConfig><SSID><name>{name}</name></SSID></SSIDConfig>
  <connectionType>ESS</connectionType>
  <connectionMode>manual</connectionMode>
  <autoSwitch>false</autoSwitch>
  <MSM><security>{security}</security></MSM>
</WLANProfile>"""
OPEN = "<authEncryption><authentication>open</authentication><encryption>none</encryption>" \
       "<useOneX>false</useOneX></authEncryption>"
WPA2 = "<authEncryption><authentication>WPA2PSK</authentication><encryption>AES</encryption>" \
       "<useOneX>false</useOneX></authEncryption><sharedKey><keyType>passPhrase</keyType>" \
       "<protected>false</protected><keyMaterial>{key}</keyMaterial></sharedKey>"


def join(ap, attempts):
    require_tool("netsh")
    require_tool("powershell")
    adapter = _wifi_adapter()
    _add_profile(ap, adapter)
    _associate(ap, adapter, attempts)
    if wait(lambda: on_camera_net(_address(adapter)), DHCP_WAIT_S):
        ui.say(f"Got {_address(adapter)} from the camera.")
    else:
        ip = random_static_ip()
        ui.say(f"No DHCP answer; using static {ip}.")
        _set_static_ip(adapter, ip)
        if not wait(lambda: _address(adapter) == ip, LINK_WAIT_S):
            raise SystemExit(f"Windows did not apply {ip} to {adapter}.")
    if not wait(lambda: _route_adapter() == adapter, LINK_WAIT_S):
        raise SystemExit(f"Joined {ap.ssid} but {CAMERA_IP} is not reachable through {adapter}.")
    ui.say("Wi-Fi connected.")


def _associate(ap, adapter, attempts):
    last = ""
    for _ in range(attempts):
        r = _netsh("wlan", "connect", f"name={ap.ssid}", f"ssid={ap.ssid}", f"interface={adapter}")
        last = r.stdout.strip() or r.stderr.strip()
        # netsh returns as soon as the request is queued; wait for the link to come up.
        if r.returncode == 0 and wait(lambda: _media_connected(adapter), 10):
            return
    raise SystemExit(f"Could not join {ap.ssid}: {last}")


def _wifi_adapter():
    # NdisPhysicalMedium 9 = native 802.11 (Wi-Fi), independent of the display language.
    name = _ps("(Get-NetAdapter -Physical | Where-Object NdisPhysicalMedium -eq 9 | "
               "Select-Object -First 1).Name")
    if not name:
        raise SystemExit("No Wi-Fi adapter found.")
    return name


def _media_connected(adapter):
    return _ps(f"(Get-NetAdapter -Name '{_q(adapter)}').MediaConnectionState") == "Connected"


def _address(adapter):
    ips = _ps(f"Get-NetIPAddress -InterfaceAlias '{_q(adapter)}' -AddressFamily IPv4 "
              "-ErrorAction SilentlyContinue | ForEach-Object IPAddress").split()
    return next((ip for ip in ips if on_camera_net(ip)), "")


def _route_adapter():
    return _ps(f"(Find-NetRoute -RemoteIPAddress {CAMERA_IP} -ErrorAction SilentlyContinue | "
               "Select-Object -First 1).InterfaceAlias")


def _uses_dhcp(adapter):
    return _ps(f"(Get-NetIPInterface -InterfaceAlias '{_q(adapter)}' -AddressFamily IPv4).Dhcp") == "Enabled"


def _add_profile(ap, adapter):
    security = WPA2.format(key=escape(ap.password)) if ap.password else OPEN
    xml = PROFILE.format(name=escape(ap.ssid), security=security)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fujisync.xml"
        path.write_text(xml, encoding="utf-8")
        r = _netsh("wlan", "add", "profile", f"filename={path}", f"interface={adapter}", "user=current")
    if r.returncode != 0:
        raise SystemExit(f"Could not add the Wi-Fi profile: {r.stdout.strip() or r.stderr.strip()}")


def _set_static_ip(adapter, ip):
    if not _is_admin():
        raise SystemExit("The camera gave no address, and setting one needs an Administrator "
                         "shell. Re-run fujisync from 'Terminal (Admin)'.")
    was_dhcp = _uses_dhcp(adapter)
    r = _netsh("interface", "ip", "set", "address", f"name={adapter}", "static",
               ip, str(CAMERA_NET.netmask))
    if r.returncode != 0:
        raise SystemExit(f"Could not set {ip} on {adapter}: {r.stdout.strip() or r.stderr.strip()}")
    if was_dhcp:
        atexit.register(_netsh, "interface", "ip", "set", "address", f"name={adapter}", "dhcp")


def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _netsh(*args):
    r = subprocess.run(["netsh", *args], capture_output=True, text=True)
    out = (r.stdout + r.stderr).lower()
    if args[0] == "wlan" and r.returncode != 0 and "location" in out:
        raise SystemExit(LOCATION_HINT)
    return r


def _ps(command):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                       capture_output=True, text=True)
    return r.stdout.strip()


def _q(s):
    """Quote for a single-quoted PowerShell string."""
    return s.replace("'", "''")
