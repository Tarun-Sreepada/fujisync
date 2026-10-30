"""OS-independent parts of joining the camera's Wi-Fi."""
from fujisync.bluetooth.join import net
from fujisync.bluetooth.join.windows import _q
from fujisync.config import CAMERA_IP


def test_static_ip_is_on_camera_net_and_not_camera():
    for _ in range(200):
        ip = net.random_static_ip()
        assert net.on_camera_net(ip) and ip != CAMERA_IP


def test_on_camera_net():
    assert not net.on_camera_net("")
    assert not net.on_camera_net("10.0.0.5")


def test_powershell_quoting():
    assert _q("Wi-Fi 'home'") == "Wi-Fi ''home''"
