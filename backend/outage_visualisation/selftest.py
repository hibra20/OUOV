"""Check that a built copy is complete and works: run it, load the example, compute a view."""

from __future__ import annotations

import http.client
import json
import tempfile
import traceback
from pathlib import Path

from .server import HOST, Server
from .workspace import Workspace


def _http(server: Server) -> None:
    cookie = ""

    def ask(method: str, path: str, body: bytes = b"", expect: int = 200, **headers) -> tuple[bytes, dict]:
        connection = http.client.HTTPConnection(HOST, server.port, timeout=30)  # never through a proxy
        connection.request(method, path, body or None, {"Cookie": cookie, **headers})
        response = connection.getresponse()
        data = response.read()
        assert response.status == expect, f"{method} {path}: {response.status} {data[:200]!r}"
        found = {k.lower(): v for k, v in response.getheaders()}
        connection.close()
        return data, found

    ask("GET", "/api/health", expect=401)
    cookie = ask("GET", f"/?key={server.key}", expect=303)[1]["set-cookie"].split(";")[0]
    page = ask("GET", "/")[0].decode()
    assert 'id="root"' in page, "the interface is missing"
    script = page.split('src="', 1)[1].split('"', 1)[0]
    assert len(ask("GET", script)[0]) > 10_000, "the interface script is missing"
    client = {"X-Outage-Visualisation-Client": "selftest"}
    loaded = json.loads(ask("POST", "/api/demo", **client)[0])
    assert len(loaded["elements"]) > 40
    view = json.dumps({"start": "2027-04-06", "end": "2027-04-06"}).encode()
    scene = json.loads(ask("POST", "/api/scene", view, **{"Content-Type": "application/json"})[0])
    assert scene["highlights"], "nothing highlighted"
    assert ask("GET", "/api/template.xlsx")[0][:2] == b"PK"


def run(window: bool = False) -> int:
    """0 if everything works."""
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            server = Server(Workspace(Path(folder)), port=0)
            server.start()
            _http(server)
            server.stop()
            print("Selbsttest Server: in Ordnung")
            if window:
                from . import desktop

                assert desktop.run(Workspace(Path(folder)), port=0, selftest=True), "the window stayed empty"
                print("Selbsttest Fenster: in Ordnung")
    except Exception:
        traceback.print_exc()
        return 1
    return 0
