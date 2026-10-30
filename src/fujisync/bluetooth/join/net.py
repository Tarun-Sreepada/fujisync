"""Helpers every join backend shares: waiting for the link, and picking a static address."""
import ipaddress
import random
import time

from fujisync.config import LAPTOP_IP_ON_CAMERA_NET

DHCP_WAIT_S = 8
LINK_WAIT_S = 15
CAMERA_NET = ipaddress.ip_interface(LAPTOP_IP_ON_CAMERA_NET).network


def on_camera_net(ip):
    return bool(ip) and ipaddress.ip_address(ip) in CAMERA_NET


def random_static_ip():
    """A random host address; a fixed one collides with devices that used it before."""
    return str(CAMERA_NET.network_address + random.randint(100, 250))


def wait(check, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.5)
    return False
