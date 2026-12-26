"""Film simulation, ISO, white balance, aperture and shutter menus (against the fake camera)."""
import struct

import pytest

from fujisync import actions
from fujisync.camera import FujiCamera, controls, exposure
from fujisync.web.live import LiveSession


@pytest.fixture
def live(camera):
    camera.props.update({0xD001: 1, 0x5005: 2, 0xD02A: 0x80000C80})
    cam = FujiCamera("127.0.0.1")
    cam.connect(live=True)
    yield cam
    cam.close()


def labels(menu):
    return [text for _, text in menu["options"]]


def test_menus_come_from_the_camera(live):
    r = controls.read(live)
    assert labels(r["film"]) == list(controls.FILM.values()) and r["film"]["label"] == "Provia"
    assert "Auto, up to 6400" in labels(r["iso"]) and "12800" in labels(r["iso"])
    assert r["iso"]["label"] == "Auto, up to 3200"
    assert labels(r["exposure"])[0] == "-3.0 EV" and labels(r["exposure"])[-1] == "+3.0 EV"  # no junk
    assert r["exposure"]["label"] == "-1.0 EV"
    assert not any(text.startswith("0x") for text in labels(r["wb"]))
    assert (r["aperture"]["label"], r["shutter"]["label"]) == ("f/2", "1/250")


@pytest.mark.parametrize("setting, value, prop, raw", [
    ("film", 11, 0xD001, 11), ("iso", 800, 0xD02A, 800), ("iso", 0x80001900, 0xD02A, 0x80001900),
    ("wb", 0x8006, 0x5005, 0x8006), ("exposure", -667, 0x5010, -667 & 0xFFFF),
])
def test_choose_writes_the_property(live, camera, setting, value, prop, raw):
    controls.choose(live, setting, value)
    assert camera.props[prop] == raw
    assert controls.read(live)[setting]["value"] == value


def test_choose_rejects_values_the_camera_does_not_list(live, camera):
    for setting, value in (("film", 99), ("iso", 123), ("iso", None), ("nope", 1), ("aperture", 999), ("shutter", None)):
        with pytest.raises(ValueError):
            controls.choose(live, setting, value)
    assert camera.props[0xD001] == 1 and camera.steps == []


def test_aperture_clicks_to_the_value(live, camera):
    controls.choose(live, "aperture", controls.F_NUMBERS.index(5.6))
    assert controls.read(live)["aperture"]["value"] == controls.F_NUMBERS.index(5.6)
    assert {step for _, step in camera.steps} == {1}


def test_a_setting_that_will_not_move_is_reported(live, camera):
    with pytest.raises(RuntimeError, match="stopped at 1/250"):  # the fake shutter never moves
        controls.choose(live, "shutter", controls.SHUTTERS.index(1 / 60))


@pytest.mark.parametrize("raw, text", [
    (0x80000000 | 250_000, "1/250"), (0x80000000 | 4_000_000, "1/4000"), (0xFFFFFFFF, None),
])
def test_fuji_shutter_property(live, camera, raw, text):
    camera.props[0xD240] = raw
    assert exposure.read(live).shutter == text


def test_parse_options_survives_an_empty_answer():
    assert controls.parse_options(b"") == {}


def test_preview_waits_for_each_new_photo(live, monkeypatch):
    monkeypatch.setattr(actions, "open_live_session", lambda: live)
    session = LiveSession()
    session.start()
    live.stream.wait_frame(0)
    session.shoot()
    assert session.preview() == b"\xff\xd8shot1\xff\xd9"
    session.shoot()
    assert session.preview() == b"\xff\xd8shot2\xff\xd9"  # not the first one again


@pytest.mark.parametrize("program, auto", [(1, ()), (2, ("aperture", "shutter")), (3, ("shutter",)), (4, ("aperture",))])
def test_settings_the_camera_picks_say_how_to_take_over(live, camera, program, auto):
    camera.props[0x500E] = program
    menus = controls.read(live)
    for name in ("aperture", "shutter"):
        assert (menus[name]["value"] is None) == (name in auto)
        assert menus[name]["label"].startswith("Auto (") == (name in auto)
    for name in auto:
        with pytest.raises(RuntimeError, match="camera is choosing"):
            controls.choose(live, name, 5)
    assert camera.steps == []  # it would accept the clicks and ignore them


def test_exposure_comp_falls_back_to_clicks(live, camera):
    camera.ignored_writes.add(0x5010)
    camera.props[0x5010] = 0
    controls.choose(live, "exposure", 1000)
    assert controls.read(live)["exposure"]["label"] == "+1.0 EV"
    assert camera.steps == [(0x902E, 1)] * 3


def test_exposure_comp_ignored_by_the_camera(live, camera, monkeypatch):
    camera.ignored_writes.add(0x5010)
    monkeypatch.setattr(exposure, "step", lambda *a: None)
    with pytest.raises(RuntimeError, match="dial to C"):
        controls.choose(live, "exposure", 1000)
