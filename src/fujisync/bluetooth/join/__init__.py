"""Join the camera's access point with the OS's own network tools.

Every backend ends with the laptop on the camera's network (DHCP if it answers, otherwise a
random static address from net.py, checked for conflicts where the OS allows) and avoids making the camera the default route where the OS allows it.
"""
from fujisync.system import LINUX, MACOS, OS, WINDOWS


def _backend():
    if OS == LINUX:
        from fujisync.bluetooth.join import linux as backend
    elif OS == MACOS:
        from fujisync.bluetooth.join import macos as backend
    elif OS == WINDOWS:
        from fujisync.bluetooth.join import windows as backend
    else:
        raise SystemExit(f"Joining the camera's Wi-Fi isn't supported on {OS}. "
                         "Join it by hand with a static IP of 192.168.0.100/24.")
    return backend


def join(ap, attempts=10):
    _backend().join(ap, attempts)
