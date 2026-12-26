"""Every URL the app answers, as small functions in one routing table."""
import asyncio
from pathlib import Path

import plotly.offline

from fujisync import actions, settings
from fujisync.config import CAMERA_THUMBS, LIBRARY_THUMBS, PHOTO_DIR
from fujisync.bluetooth import pairing, store
from fujisync.camera import PTPError
from fujisync.library import indexer
from fujisync.web import views
from fujisync.web.jobs import Job
from fujisync.web.live import LiveSession
from fujisync.web.responses import FileResponse, Response, StreamResponse, error, json_response
from fujisync.web.reload import code_changed

STATIC = Path(__file__).parent / "static"
JOB = Job()
LIVE = LiveSession()
_PLOTLY_JS = None


def enable_usb(main):
    """Let live view use the USB cable (camera in X WEBCAM mode) as well as Wi-Fi."""
    global LIVE
    from fujisync.web.autolive import AutoLiveSession
    from fujisync.web.usblive import UsbLiveSession
    LIVE = AutoLiveSession(LiveSession(), UsbLiveSession(main), actions.use_usb)


# ---- pages & static ----
def index(req):
    return FileResponse(STATIC / "index.html")


def static(req, name):
    return FileResponse(STATIC / name)


def style(req, name):
    return FileResponse(STATIC / "style" / name)


def plotly_js(req):
    global _PLOTLY_JS
    _PLOTLY_JS = _PLOTLY_JS or plotly.offline.get_plotlyjs().encode()
    return Response(200, _PLOTLY_JS, "application/javascript")


def library_thumb(req, name):
    return FileResponse(LIBRARY_THUMBS / name)


def camera_thumb(req, name):
    return FileResponse(CAMERA_THUMBS / name)


# ---- data ----
def status(req):
    p = store.load()
    return json_response({
        "paired": p and {"name": p.name, "firmware": p.firmware, "address": p.address},
        "dest": str(PHOTO_DIR), "client_name": settings.client_name(), "job": JOB.snapshot(), "live": LIVE.on, "shots": LIVE.shots,
        "transport": LIVE.transport,
        "stale": code_changed(),
    })


def library(req):
    return json_response(views.library())


def stats(req):
    return json_response(views.stats(req.query))


def photo_file(req):
    path = req.query.get("path", "")
    if path not in views.library_paths():  # only files in the library index
        return error("not in library", 403)
    return FileResponse(Path(path))


def set_client_name(req):
    try:
        return json_response({"client_name": settings.set_client_name(req.json.get("name"))})
    except ValueError as e:
        return error(str(e))


# ---- jobs ----
def _start(name, fn):
    if LIVE.on and name != "Live view":
        return error("Stop live view first", 409)
    if not JOB.start(name, fn):
        return error(f"{JOB.name} is still running", 409)
    return json_response({"started": name}, 202)


def start_pair(req):
    return _start("Pairing", lambda: asyncio.run(pairing.pair()))


def start_sync(req):
    return _start("Thumbnail sync", actions.sync_thumbnails)


def start_download(req):
    keys = req.json.get("keys") or []
    if not keys:
        return error("Nothing selected")
    return _start("Download", lambda: actions.download(keys))


def start_index(req):
    return _start("Indexing", indexer.index)


# ---- live view ----
def live_start(req):
    return _start("Live view", LIVE.start)


def live_shoot(req):
    try:
        LIVE.shoot()
    except Exception as e:
        return error(str(e), 500)
    return json_response({"ok": True, "shots": LIVE.shots})


def live_exposure(req):
    try:
        return json_response(LIVE.exposure().as_dict())
    except Exception as e:
        return error(str(e), 409)


def live_step(req):
    try:
        return json_response(LIVE.step(req.json.get("setting"), int(req.json.get("delta", 0))).as_dict())
    except PTPError as e:
        return error(f"Camera refused (0x{e.code:04X}). Is that dial set to A?", 409)
    except Exception as e:
        return error(str(e), 400)


def live_controls(req):
    try:
        return json_response(LIVE.controls())
    except Exception as e:
        return error(str(e), 409)


def live_choose(req):
    try:
        return json_response(LIVE.choose(req.json.get("setting"), req.json.get("value")))
    except PTPError as e:
        return error(f"The camera refused (0x{e.code:04X}). Check its dials, and that it isn't on AUTO.", 409)
    except ValueError as e:
        return error(str(e))
    except Exception as e:
        return error(str(e), 409)


def live_preview(req):
    try:
        return Response(200, LIVE.preview(), "image/jpeg")
    except Exception as e:
        return error(str(e), 504)


def live_stop(req):
    LIVE.stop()
    return json_response({"ok": True})


def live_last_shot(req):
    if not LIVE.last_shot:
        return error("no shot yet", 404)
    return Response(200, LIVE.last_shot, "image/jpeg")


def live_stream(req):
    if not LIVE.on:
        return error("live view is not running", 409)
    stream = LIVE.stream

    def frames():
        last = 0
        while stream.running:
            got = stream.wait_frame(last, timeout=5)
            if got:
                last, jpg = got
                yield jpg

    return StreamResponse(frames)


def usb_settings(req):
    if LIVE.transport != "usb":
        return error("not in USB mode", 409)
    LIVE.refresh_battery()
    return json_response(LIVE.settings())


def set_usb_settings(req):
    if LIVE.transport != "usb":
        return error("not in USB mode", 409)
    try:
        return json_response(LIVE.configure(req.json.get("size"), req.json.get("quality")))
    except ValueError as e:
        return error(str(e))
    except Exception as e:
        return error(str(e), 500)


GET = {
    "/": index,
    "/api/status": status,
    "/api/library": library,
    "/api/stats": stats,
    "/api/file": photo_file,
    "/api/live.mjpg": live_stream,
    "/api/live/last-shot.jpg": live_last_shot,
    "/api/live/preview.jpg": live_preview,
    "/api/live/exposure": live_exposure,
    "/api/live/controls": live_controls,
    "/api/live/usb": usb_settings,
    "/static/plotly.min.js": plotly_js,
}
GET_PREFIX = {  # prefix -> handler(req, filename)
    "/static/style/": style,  # before /static/: the first match wins
    "/static/": static,
    "/thumbs/library/": library_thumb,
    "/thumbs/camera/": camera_thumb,
}
POST = {
    "/api/pair": start_pair,
    "/api/settings/client-name": set_client_name,
    "/api/sync": start_sync,
    "/api/download": start_download,
    "/api/index": start_index,
    "/api/live/start": live_start,
    "/api/live/shoot": live_shoot,
    "/api/live/stop": live_stop,
    "/api/live/step": live_step,
    "/api/live/choose": live_choose,
    "/api/live/usb": set_usb_settings,
}
