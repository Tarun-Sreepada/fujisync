"""Windows: netsh WLAN profile plus a static IP with no gateway (so no default route).

Setting the IP needs an Administrator shell. The adapter goes back to DHCP when fujisync exits.
"""
import atexit
import ipaddress
import re
import subprocess
import tempfile
import time
from pathlib import Path
from xml.sax.saxutils import escape

from fujisync import ui
from fujisync.config import LAPTOP_IP_ON_CAMERA_NET
from fujisync.system import require_tool

PROFILE = """<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
  <name>{name}</name>
  <SSIDConfig><SSID><name>{name}</name></SSID></SSIDConfig>
  <connectionType>ESS</connectionType>
  <connectionMode>manual</connectionMode>
  <MSM><security>{security}</security></MSM>
</WLANProfile>"""
OPEN = "<authEncryption><authentication>open</authentication><encryption>none</encryption>" \
       "<useOneX>false</useOneX></authEncryption>"
WPA2 = "<authEncryption><authentication>WPA2PSK</authentication><encryption>AES</encryption>" \
       "<useOneX>false</useOneX></authEncryption><sharedKey><keyType>passPhrase</keyType>" \
       "<protected>false</protected><keyMaterial>{key}</keyMaterial></sharedKey>"


def join(ap, attempts):
    require_tool("netsh")
    adapter = _wifi_adapter()
    _add_profile(ap, adapter)
    last = ""
    for _ in range(attempts):
        r = subprocess.run(["netsh", "wlan", "connect", f"name={ap.ssid}", f"interface={adapter}"],
                           capture_output=True, text=True)
        last = (r.stderr or r.stdout).strip()
        time.sleep(3)
        if r.returncode == 0 and _connected_ssid() == ap.ssid:
            _set_static_ip(adapter)
            ui.say("Wi-Fi connected.")
            return
    raise SystemExit(f"Could not join {ap.ssid}: {last}")


def _wifi_adapter():
    out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True).stdout
    m = re.search(r"^\s*Name\s*:\s*(.+?)\s*$", out, re.M)
    if not m:
        raise SystemExit("No Wi-Fi adapter found.")
    return m.group(1)


def _connected_ssid():
    out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True).stdout
    m = re.search(r"^\s*SSID\s*:\s*(.+?)\s*$", out, re.M)
    return m and m.group(1)


def _add_profile(ap, adapter):
    security = WPA2.format(key=escape(ap.password)) if ap.password else OPEN
    xml = PROFILE.format(name=escape(ap.ssid), security=security)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "fujisync.xml"
        path.write_text(xml, encoding="utf-8")
        subprocess.run(["netsh", "wlan", "add", "profile", f"filename={path}",
                        f"interface={adapter}", "user=current"], capture_output=True, check=True)


def _set_static_ip(adapter):
    iface = ipaddress.ip_interface(LAPTOP_IP_ON_CAMERA_NET)
    r = subprocess.run(["netsh", "interface", "ip", "set", "address", f"name={adapter}", "static",
                        str(iface.ip), str(iface.netmask)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"Could not set a static IP on {adapter} (run as Administrator): "
                         f"{(r.stderr or r.stdout).strip()}")
    atexit.register(subprocess.run, ["netsh", "interface", "ip", "set", "address",
                                     f"name={adapter}", "dhcp"], capture_output=True)
