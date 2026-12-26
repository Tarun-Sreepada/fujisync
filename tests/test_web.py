"""The HTTP layer: routing, path safety, the job runner."""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from fujisync.web import routes
from fujisync.web.jobs import Job, LineLog
from fujisync.web.server import Handler


@pytest.fixture
def server(isolated):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(url):
    try:
        with urllib.request.urlopen(url) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def test_index_and_static(server):
    assert get(server + "/")[0] == 200
    assert get(server + "/static/main.js")[0] == 200
    status, body = get(server + "/static/plotly.min.js")
    assert status == 200 and len(body) > 1_000_000


def test_page_stylesheets_are_served(server):
    page = get(server + "/")[1].decode()
    sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', page)
    assert len(sheets) == 3
    assert all(get(server + href)[0] == 200 for href in sheets)


def test_status_and_library_empty(server):
    s = json.loads(get(server + "/api/status")[1])
    assert s["live"] is False and s["job"]["running"] is False
    assert json.loads(get(server + "/api/library")[1])["items"] == []


def test_file_outside_library_is_refused(server):
    assert get(server + "/api/file?path=/etc/passwd")[0] == 403


def test_prefix_routes_strip_directories(server):
    assert get(server + "/thumbs/camera/..%2F..%2F..%2Fetc%2Fpasswd")[0] == 404


def test_unknown_route(server):
    assert get(server + "/nope")[0] == 404


def test_line_log_replaces_progress_lines():
    log = LineLog()
    log.write("start\n")
    log.write("\r10%")
    log.write("\r50%")
    log.write("\ndone\n")
    assert log.lines == ["start", "50%", "done"]


def test_job_reports_system_exit_as_error():
    job = Job()
    assert job.start("x", lambda: (_ for _ in ()).throw(SystemExit("camera busy")))
    while job.running:
        time.sleep(0.01)
    assert job.error == "camera busy"


def test_routes_table_handlers_exist():
    assert all(callable(h) for h in [*routes.GET.values(), *routes.POST.values(), *routes.GET_PREFIX.values()])


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_client_name_setting(server):
    assert json.loads(get(server + "/api/status")[1])["client_name"] == "fujisync"
    assert post(server + "/api/settings/client-name", {"name": "  Tarun's Mac "}) == (200, {"client_name": "Tarun's Mac"})
    assert json.loads(get(server + "/api/status")[1])["client_name"] == "Tarun's Mac"
    assert post(server + "/api/settings/client-name", {"name": "x" * 27})[0] == 400
