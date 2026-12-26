"""HTTP plumbing: parse the request, dispatch through routes, send the response."""
import json
import mimetypes
import sys
import threading
import urllib.parse
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fujisync import actions
from fujisync.config import WEB_HOST, WEB_PORT
from fujisync.web import routes
from fujisync.web.responses import FileResponse, Response, StreamResponse, error


@dataclass
class Request:
    path: str
    query: dict
    json: dict


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        req = self._parse()
        handler, args = self._route(method, req.path)
        try:
            resp = handler(req, *args) if handler else error("not found", 404)
        except Exception as e:
            resp = error(f"{type(e).__name__}: {e}", 500)
        self._send(resp)

    def _parse(self):
        u = urllib.parse.urlparse(self.path)
        query = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        body = {}
        if self.command == "POST":
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            body = json.loads(raw or b"{}")
        return Request(u.path, query, body)

    @staticmethod
    def _route(method, path):
        table = routes.GET if method == "GET" else routes.POST
        if path in table:
            return table[path], ()
        if method == "GET":
            for prefix, handler in routes.GET_PREFIX.items():
                if path.startswith(prefix):
                    name = Path(urllib.parse.unquote(path[len(prefix):])).name  # no subdirs / '..'
                    return handler, (name,)
        return None, ()

    # ---- sending ----
    def _send(self, resp):
        if isinstance(resp, FileResponse):
            return self._send_file(resp)
        if isinstance(resp, StreamResponse):
            return self._send_stream(resp)
        self._headers(resp.status, resp.content_type, len(resp.body))
        self.wfile.write(resp.body)

    def _headers(self, status, ctype, length=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _send_file(self, resp):
        if not resp.path.is_file():
            return self._send(error("not found", 404))
        ctype = resp.content_type or mimetypes.guess_type(resp.path.name)[0] or "application/octet-stream"
        self._headers(200, ctype, resp.path.stat().st_size)
        with open(resp.path, "rb") as f:
            while chunk := f.read(1 << 20):
                self.wfile.write(chunk)

    def _send_stream(self, resp):
        b = resp.boundary.encode()
        self._headers(200, f"multipart/x-mixed-replace; boundary={resp.boundary}")
        try:
            for jpg in resp.frames():
                self.wfile.write(b"--" + b + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass


def serve(host=WEB_HOST, port=WEB_PORT, open_browser=True, transport=None):
    srv = ThreadingHTTPServer((host, port), Handler)
    main = None
    if sys.platform == "darwin" and transport != "wifi":
        # USB (ImageCaptureCore) needs the main thread, so the server moves to a background one
        from fujisync.camera.usb import MainThread
        main = MainThread()
        routes.enable_usb(main)
    actions.configure(transport, main)
    shown = "127.0.0.1" if host in ("0.0.0.0", "") else host
    url = f"http://{shown}:{port}/"
    print(f"fujisync app running at {url}  (listening on {host or '*'}:{port}; Ctrl+C to quit)")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("WARNING: reachable from other machines. There is no login: anyone who can reach "
              "this port can control the camera and read your photos. Put it behind a VPN or "
              "an authenticating reverse proxy.")
    if open_browser:
        webbrowser.open(url)
    try:
        if main:
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            main.run(lambda: False)
        else:
            srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        routes.LIVE.stop()
