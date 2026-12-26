"""Command line: `fujisync <command>`."""
import argparse
import asyncio
import signal
from pathlib import Path

from fujisync import actions, ui
from fujisync.config import PHOTO_DIR, WEB_HOST, WEB_PORT


def cmd_pair(args):
    from fujisync.bluetooth import pairing
    asyncio.run(pairing.pair())


def cmd_wifi(args):
    from fujisync.bluetooth import wifi
    wifi.wake_and_join()


def cmd_sync(args):
    actions.sync_thumbnails()


def cmd_download(args):
    actions.download(args.keys, Path(args.dir))


def cmd_list(args):
    with actions.connected_camera() as cam:
        for info in cam.objects():
            ui.say(f"{info.handle:5d}  {info.name:<16} {info.width}x{info.height}  {info.captured}")


def cmd_index(args):
    from fujisync.library import indexer
    indexer.index(args.dirs or [PHOTO_DIR])


def cmd_stats(args):
    from fujisync.library import frame
    from fujisync.stats import analysis, export, summary
    df = frame.load()
    h = summary.headline(df)
    ui.say(f"{h['photos']} photos over {h['days']} day(s) ({h['first']} → {h['last']})")
    for key in ("film", "lens", "focal", "aperture", "shutter", "iso"):
        value, share = h[key]
        ui.say(f"  {key:<9} {value}  ({share:.0%})")
    for line in analysis.insights(df):
        ui.say(f"  • {line}")
    if args.png or args.html:
        ui.say(f"Wrote {export.png(df) if args.png else ''} {export.html(df) if args.html else ''}".strip())


def cmd_webcam(args):
    from fujisync import webcam
    webcam.run(mirror=args.mirror, size=args.size, quality=args.quality)


def cmd_app(args):
    from fujisync.web.server import serve
    serve(host=args.host, port=args.port, open_browser=not args.no_open, transport=args.transport)


def _link_options(parser):
    """The link is picked automatically; these force it."""
    g = parser.add_mutually_exclusive_group()
    g.add_argument("--usb", dest="transport", action="store_const", const="usb",
                   help="macOS: only use the USB cable (default: use it if the camera is plugged in)")
    g.add_argument("--wifi", dest="transport", action="store_const", const="wifi",
                   help="use Wi-Fi even if the cable is plugged in")


def build_parser():
    p = argparse.ArgumentParser(prog="fujisync", description=__import__("fujisync").__doc__)
    p.add_argument("-v", "--verbose", action="store_true", help="log every protocol step")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("pair", help="pair over Bluetooth (camera in Pairing Registration)").set_defaults(fn=cmd_pair)
    sub.add_parser("wifi", help="wake the camera's Wi-Fi and join it").set_defaults(fn=cmd_wifi)
    y = sub.add_parser("sync", help="cache thumbnails of everything on the card")
    _link_options(y)
    y.set_defaults(fn=cmd_sync)
    l = sub.add_parser("list", help="list photos on the card")
    _link_options(l)
    l.set_defaults(fn=cmd_list)
    d = sub.add_parser("download", help="download full files (all new ones if no keys given)")
    d.add_argument("keys", nargs="*", help="photo keys from the cache (NAME|CAPTURED)")
    d.add_argument("--dir", default=str(PHOTO_DIR))
    _link_options(d)
    d.set_defaults(fn=cmd_download)
    i = sub.add_parser("index", help="scan photo folders into the library")
    i.add_argument("dirs", nargs="*")
    i.set_defaults(fn=cmd_index)
    s = sub.add_parser("stats", help="print shooting stats; optionally export them")
    s.add_argument("--png", action="store_true", help="seaborn overview image")
    s.add_argument("--html", action="store_true", help="interactive plotly page")
    s.set_defaults(fn=cmd_stats)
    w = sub.add_parser("webcam", help="use live view as a virtual webcam (needs OBS's virtual camera)")
    w.add_argument("--mirror", action="store_true", help="flip the picture horizontally")
    _link_options(w)
    w.add_argument("--size", choices=["1024", "640", "320"], default="1024", help="USB frame width (default %(default)s)")
    w.add_argument("--quality", choices=["fine", "basic"], default="fine", help="USB JPEG quality (default %(default)s)")
    w.set_defaults(fn=cmd_webcam)
    a = sub.add_parser("app", help="open the app in your browser")
    a.add_argument("--host", default=WEB_HOST, help="address to listen on (env FUJISYNC_HOST; default %(default)s)")
    a.add_argument("--port", type=int, default=WEB_PORT, help="port (env FUJISYNC_PORT; default %(default)s)")
    a.add_argument("--no-open", action="store_true")
    _link_options(a)
    a.set_defaults(fn=cmd_app)
    return p


def _interrupt(*_):
    raise KeyboardInterrupt


def main(argv=None):
    args = build_parser().parse_args(argv)
    ui.VERBOSE = args.verbose
    actions.configure(getattr(args, "transport", None))
    # Closing the terminal or a plain kill should clean up like Ctrl+C does: a camera left under
    # USB control keeps its own screen and dials off.
    for name in ("SIGTERM", "SIGHUP"):  # Windows has no SIGHUP
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _interrupt)
    try:
        args.fn(args)
    except KeyboardInterrupt:
        ui.say("\nInterrupted.")
