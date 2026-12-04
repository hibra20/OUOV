"""Hostile input, other web pages, other users of the machine, and the promise to stay offline."""

import socket
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from outage_visualisation.api import MAX_MAP, create_app
from outage_visualisation.svg_map import MapError, load_map
from outage_visualisation.workspace import Workspace

CLIENT = {"X-Outage-Visualisation-Client": "test"}


def small_map(shape: str = "", root: str = "") -> bytes:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" data-schema="gridplanner-svg/1" {root}>'
            f'<g id="A" data-type="UA" data-code="A"><circle cx="1" cy="1" r="1" {shape}/></g></svg>').encode()


def client(tmp_path, **options) -> TestClient:
    app = create_app(Workspace(tmp_path), **options)
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


@pytest.mark.parametrize("value", [
    r"\75rl(http://example.org/x.svg#a)",
    r"u\72l(http://example.org/x.svg#a)",
    "image-set('http://example.org/a.png' 1x)",
    "image('http://example.org/a.png')",
    "url(#a) url(http://example.org/b)",
])
def test_no_external_reference_survives(value):
    svg, _ = load_map(small_map(f'fill="{value}"'))
    assert "example.org" not in svg


def test_local_references_survive():
    svg, _ = load_map(small_map('filter="url(#soft)" transform="translate(1 2) rotate(3)"'))
    assert "url(#soft)" in svg and "rotate(3)" in svg


@pytest.mark.parametrize("width", ["abc", "nan", "inf", "-1", "0"])
def test_a_bad_line_width_is_a_readable_error(width):
    with pytest.raises(MapError):
        load_map(small_map(root=f'data-line-width="{width}"'))


def test_a_deeply_nested_map_is_a_readable_error():
    data = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1" data-schema="gridplanner-svg/1">'
            + b"<g>" * 5000 + b"</g>" * 5000 + b"</svg>")
    with pytest.raises(MapError):
        load_map(data)


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_no_api_documentation_that_loads_from_the_internet(tmp_path, path):
    assert client(tmp_path).get(path).status_code == 404


def test_every_answer_forbids_foreign_content(tmp_path):
    headers = client(tmp_path).get("/api/health").headers
    policy = headers["content-security-policy"]
    assert "default-src 'self'" in policy and "frame-ancestors 'none'" in policy
    assert "http:" not in policy and "https:" not in policy
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["cache-control"] == "no-store"


def test_an_oversized_body_is_refused_before_it_is_read(tmp_path):
    response = client(tmp_path).post("/api/map", content=b"x" * (MAX_MAP + 2 * 1024 * 1024))
    assert response.status_code == 413


def test_with_a_key_only_who_holds_it_gets_in(tmp_path):
    app = client(tmp_path, key="s3cret", port=4711)
    assert app.get("/api/health").status_code == 401
    assert app.get("/?key=wrong", follow_redirects=False).status_code == 401
    entry = app.get("/?key=s3cret", follow_redirects=False)
    assert entry.status_code == 303 and entry.headers["location"] == "/"
    cookie = entry.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "4711" in cookie
    assert app.get("/api/health").status_code == 200  # the client keeps the cookie
    app.cookies.clear()
    assert app.get("/?key=s3cret", follow_redirects=False).status_code == 401  # works once


def test_unknown_host_names_are_refused(tmp_path):
    app = client(tmp_path)
    assert app.get("/api/health", headers={"host": "example.org"}).status_code == 400


def test_saving_through_the_program_exists_only_in_its_own_window(tmp_path):
    assert client(tmp_path).post("/api/save?name=a.svg", headers=CLIENT, content=b"x").status_code == 404
    stored = []
    app = client(tmp_path, save=lambda name, data: stored.append((name, data)) or True)
    assert app.get("/api/meta").json()["window"] is True
    assert app.post("/api/save?name=a.svg", content=b"x").status_code == 403  # no other web page
    assert app.post("/api/save?name=../../a.svg", headers=CLIENT, content=b"x").json() == {"saved": True}
    assert stored == [("a.svg", b"x")]


OFFLINE = """
import socket
from outage_visualisation.offline import forbid_network
forbid_network()
server = socket.socket(); server.bind(("127.0.0.1", 0)); server.listen()
socket.create_connection(server.getsockname(), timeout=2).close()
for attempt in (lambda: socket.create_connection(("192.0.2.1", 80), timeout=0.2),
                lambda: socket.getaddrinfo("example.org", 80),
                lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("192.0.2.1", 53)),
                lambda: socket.socket().bind(("0.0.0.0", 0))):
    try:
        attempt()
    except PermissionError:
        continue
    raise SystemExit("reached the network")
print("offline")
"""


def test_the_program_cannot_reach_the_network():
    # in its own process: the guard cannot be taken back
    done = subprocess.run([sys.executable, "-c", OFFLINE], capture_output=True, text=True, timeout=30)
    assert done.stdout.strip() == "offline", done.stderr
