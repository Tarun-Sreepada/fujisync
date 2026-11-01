"""Thumbnail sync (cache only) and full-size downloads on request."""
import os
import time
from pathlib import Path

from fujisync import ui
from fujisync.config import CAMERA_THUMBS
from fujisync.camera import catalog
from fujisync.camera.codes import MAX_PARTIAL


def sync_thumbnails(cam):
    """Cache info + thumbnail for every photo on the card. No full-size downloads."""
    CAMERA_THUMBS.mkdir(parents=True, exist_ok=True)
    known = catalog.load().by_key()
    photos, fetched, total = [], 0, cam.num_objects
    for n, info in enumerate(cam.objects(), 1):
        cached = known.get(info.key)
        if cached and cached.thumb_path.exists():
            photos.append(cached)
            continue
        ui.progress(f"[{n}/{total}] thumbnail {info.name}")
        photos.append(_save_thumbnail(cam, info))
        fetched += 1
    catalog.save(cam.cam_name, photos)
    ui.end_progress()
    ui.say(f"Camera has {total} photo(s); fetched {fetched} new thumbnail(s).")
    return photos


def _save_thumbnail(cam, info):
    name = f"{info.captured or 'nodate'}_{info.name}.jpg".replace("/", "_")
    (CAMERA_THUMBS / name).write_bytes(cam.thumbnail(info.handle))
    return catalog.CameraPhoto(info.key, info.name, info.captured, info.width, info.height, info.format, name)


def download(cam, dest: Path, keys=None):
    """Download full files for the given photo keys (all new photos if keys is empty)."""
    dest.mkdir(parents=True, exist_ok=True)
    todo = _select(cam, dest, set(keys or []))
    for n, info in enumerate(todo, 1):
        download_one(cam, info, dest / info.name, label=f"[{n}/{len(todo)}]")
    ui.say(f"Done: {len(todo)} downloaded -> {dest}")
    return todo


def _select(cam, dest, wanted):
    todo = []
    for info in cam.objects():
        if (not wanted or info.key in wanted) and not (dest / info.name).exists():
            todo.append(info)
        if wanted and len(todo) == len(wanted):
            break
    return todo


def download_one(cam, info, path: Path, label=""):
    """Write via a .part file so an interrupted download never looks complete."""
    cam.set_full_size_mode(True)
    try:
        info = cam.object_info(info.handle)  # with D227=1 the size is the real one
        tmp = path.with_name(path.name + ".part")
        t0 = time.time()
        with open(tmp, "wb") as f:
            got = 0
            while got < info.size:
                chunk = cam.read_partial(info.handle, got, min(MAX_PARTIAL, info.size - got))
                if not chunk:
                    raise RuntimeError("camera returned an empty chunk")
                f.write(chunk)
                got += len(chunk)
                rate = got / max(time.time() - t0, 1e-6)
                ui.progress(f"{label} {info.name}  {ui.human_size(got)}/{ui.human_size(info.size)}  {ui.human_size(rate)}/s")
        os.replace(tmp, path)
        ui.end_progress()
    finally:
        cam.set_full_size_mode(False)
