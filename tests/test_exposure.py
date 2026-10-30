"""Exposure readout + stepping in live view (against the fake camera)."""
import pytest

from fujisync.camera import FujiCamera, PTPError, exposure


def test_decoders():
    assert exposure._f_number(200) == "f/2"
    assert exposure._shutter(40) == "1/250"
    assert exposure._bias(0xFC18) == "-1.0 EV"
    assert exposure._bias(0x0000FC18 | 0xFFFF0000) == "-1.0 EV"  # sign-extended 32-bit
    assert exposure._bias(0) == "±0 EV"
    assert exposure._iso(0x80000C80) == "Auto ISO 3200"
    assert exposure._iso(640) == "ISO 640"


@pytest.fixture
def live(camera):
    cam = FujiCamera("127.0.0.1")
    cam.connect(live=True)
    yield cam
    cam.close()


def test_read_in_live_view(live):
    e = exposure.read(live)
    assert (e.aperture, e.shutter, e.exposure, e.iso) == ("f/2", "1/250", "-1.0 EV", "Auto ISO 3200")


def test_step_sends_direction_flags(live, camera):
    exposure.step(live, "aperture", 1)
    exposure.step(live, "shutter", -1)
    assert camera.steps == [(0x902D, 1), (0x902C, -1)]
    sent = [p[0] for op, p in camera.ops if op in (0x902C, 0x902D)]
    assert sent == [1, 0]  # never 0xFFFFFFFF: the camera reads any non-zero as "up"


def test_exposure_comp_goes_both_ways(live):
    assert exposure.step(live, "exposure", -1).exposure == "-1.3 EV"
    assert exposure.step(live, "exposure", 2).exposure == "-0.7 EV"


def test_step_refused_raises(live, camera):
    camera.refuse_steps = True
    with pytest.raises(PTPError):
        exposure.step(live, "exposure", 1)


def test_unknown_setting(live):
    with pytest.raises(ValueError):
        exposure.step(live, "iso", 1)
