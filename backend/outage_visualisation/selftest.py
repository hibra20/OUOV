"""Check that a built copy is complete and works: run it, load the example, compute a view."""

from __future__ import annotations

import faulthandler
import http.client
import json
import shutil
import tempfile
import time
import traceback
from contextlib import contextmanager
from pathlib import Path

from .security import TOKEN_HEADER
from .server import HOST, Server
from .workspace import Workspace


class SelftestError(Exception):
    pass


def check(condition: object, message: str) -> None:
    """Like ``assert``, but also in a Python that runs optimised."""
    if not condition:
        raise SelftestError(message)


@contextmanager
def _scratch():
    """A folder for one run. Windows' web view lets go of its files only a moment after its
    window closed; what is still held then stays behind and is no fault of the copy tested.
    (``TemporaryDirectory(ignore_cleanup_errors=True)`` raises in that case on Python 3.13.)"""
    folder = Path(tempfile.mkdtemp(prefix="gridhorizon-selbsttest-"))
    try:
        yield folder
    finally:
        for _ in range(10):
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                break
            time.sleep(0.5)


def _http(server: Server) -> None:
    cookie = token = ""

    def ask(method: str, path: str, body: bytes = b"", expect: int = 200, **headers) -> tuple[bytes, dict]:
        connection = http.client.HTTPConnection(HOST, server.port, timeout=30)  # never through a proxy
        connection.request(method, path, body or None, {"Cookie": cookie, TOKEN_HEADER: token, **headers})
        response = connection.getresponse()
        data = response.read()
        check(response.status == expect, f"{method} {path}: {response.status} {data[:200]!r}")
        found = {k.lower(): v for k, v in response.getheaders()}
        connection.close()
        return data, found

    ask("GET", "/api/health", expect=401)
    entry = ask("GET", f"/?key={server.key}", expect=303)[1]
    cookie = entry["set-cookie"].split(";")[0]
    ask("GET", "/api/health", expect=401)  # the cookie alone is not enough
    token = entry["location"].split("#sitzung=")[1]
    page = ask("GET", "/")[0].decode()
    check('id="root"' in page, "the interface is missing")
    script = page.split('src="', 1)[1].split('"', 1)[0]
    check(len(ask("GET", script)[0]) > 10_000, "the interface script is missing")
    client = {"X-Outage-Visualisation-Client": "selftest"}
    loaded = json.loads(ask("POST", "/api/demo", **client)[0])
    check({f"SK-380-DEMO0003_B{i}" for i in (1, 2, 3)} <= {e["code"] for e in loaded["elements"]},
          "the example map is missing an independent leg")
    view = json.dumps({"start": "2027-04-06", "end": "2027-04-06"}).encode()
    scene = json.loads(ask("POST", "/api/scene", view, **client, **{"Content-Type": "application/json"})[0])
    check(scene["highlights"], "nothing highlighted")
    check(ask("GET", "/api/template.xlsx")[0][:2] == b"PK", "the template is not a workbook")


def run(window: bool = False) -> int:
    """0 if everything works."""
    try:
        with _scratch() as folder:
            server = Server(Workspace(folder), port=0)
            server.start()
            _http(server)
            server.stop()
            print("Selbsttest Server: in Ordnung")
            if window:
                # A native GUI loop can hang without raising a Python exception. Keep its
                # thread stacks in the build log and fail before the outer build timeout.
                faulthandler.dump_traceback_later(90, exit=True)
                try:
                    from . import desktop

                    print("Selbsttest Fenster: starte …", flush=True)
                    check(desktop.run(Workspace(folder), port=0, selftest=True), "the window stayed empty")
                    print("Selbsttest Fenster: in Ordnung", flush=True)
                finally:
                    faulthandler.cancel_dump_traceback_later()
    except Exception:
        traceback.print_exc()
        return 1
    return 0
