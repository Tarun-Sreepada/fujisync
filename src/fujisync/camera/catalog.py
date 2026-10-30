"""The cached listing of what's on the card (written by a thumbnail sync)."""
import json
import os
import time
from dataclasses import asdict, dataclass

from fujisync.config import CAMERA_INDEX, CAMERA_THUMBS


@dataclass
class CameraPhoto:
    key: str
    name: str
    captured: str
    width: int
    height: int
    format: int
    thumb: str  # filename inside CAMERA_THUMBS

    @property
    def thumb_path(self):
        return CAMERA_THUMBS / self.thumb


@dataclass
class Catalog:
    camera: str | None
    updated: str | None
    photos: list[CameraPhoto]

    def by_key(self):
        return {p.key: p for p in self.photos}


def load():
    try:
        d = json.loads(CAMERA_INDEX.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return Catalog(None, None, [])
    return Catalog(d.get("camera"), d.get("updated"), [CameraPhoto(**p) for p in d.get("photos", [])])


def save(camera, photos):
    CAMERA_INDEX.parent.mkdir(parents=True, exist_ok=True)
    data = {"camera": camera, "updated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "photos": [asdict(p) for p in photos]}
    tmp = CAMERA_INDEX.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, CAMERA_INDEX)
