import itertools
import os

import pytest

from mock_camera import MockCamera, Photo

_ports = itertools.count(46000 + (os.getpid() % 500) * 10, 10)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """Point every app path at a temp dir so tests never touch real data."""
    from fujisync import config
    from fujisync.camera import catalog, transfer
    from fujisync.library import db, indexer
    paths = {
        "PHOTO_DIR": tmp_path / "photos", "CAMERA_INDEX": tmp_path / "cache" / "camera.json",
        "CAMERA_THUMBS": tmp_path / "cache" / "thumbs", "LIBRARY_DB": tmp_path / "data" / "library.db",
        "LIBRARY_THUMBS": tmp_path / "data" / "thumbs",
        "SETTINGS_FILE": tmp_path / "config" / "settings.json",
    }
    for mod in (config, catalog, transfer, db, indexer):
        for name, value in paths.items():
            if hasattr(mod, name):
                monkeypatch.setattr(mod, name, value)
    return paths


@pytest.fixture
def camera(monkeypatch):
    """A fake camera on free localhost ports; FujiCamera is pointed at it."""
    from fujisync.camera import session
    base = next(_ports)
    photos = [Photo("DSCF0002.JPG", "20261030T120500", os.urandom(1_500_000)),
              Photo("DSCF0001.JPG", "20261030T120000", os.urandom(300_000))]
    cam = MockCamera(photos, base)
    monkeypatch.setattr(session, "CMD_PORT", base)
    monkeypatch.setattr(session, "EVENT_PORT", base + 1)
    monkeypatch.setattr(session, "VIDEO_PORT", base + 2)
    yield cam
    cam.close()
