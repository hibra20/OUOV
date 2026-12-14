"""The local web server: bound to the loopback interface, opened with a one-time key."""

from __future__ import annotations

import secrets
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import uvicorn

from .api import create_app
from .places import web_dir
from .workspace import Workspace, _replace

HOST = "127.0.0.1"  # local only; do not bind to a network address
_PORTS = range(20000, 32768)  # below the ports the systems hand out on their own


def usual_port(root: Path) -> int:
    """The port of this installation: kept, so that the browser finds its remembered
    settings again, and its own, so that nobody can wait for the program on a known one."""
    stored = root / "port"
    try:
        port = int(stored.read_text(encoding="ascii"))
    except (OSError, ValueError):
        port = 0
    if port not in _PORTS:
        port = _PORTS.start + secrets.randbelow(len(_PORTS))
        try:
            _replace(stored, str(port).encode("ascii"))
        except OSError:
            pass  # a new one next time
    return port


def _bind(wanted: int, strict: bool = False) -> socket.socket:
    """``strict``: this port or none."""
    for port in (wanted,) if strict else (wanted, 0):  # 0: any free port
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform == "win32":  # nobody else gets the same port while we hold it
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:  # on Windows this option would allow two programs on one port
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((HOST, port))
            return listener
        except OSError:
            listener.close()
            if strict or port == 0:
                raise
    raise AssertionError("unreachable")


class Server:
    def __init__(self, workspace: Workspace, port: Optional[int] = None, key: bool = True,
                 save: Optional[Callable[[str, bytes], bool]] = None, strict: bool = False) -> None:
        self.workspace = workspace
        if port is None:
            port = usual_port(workspace.root)
        self.socket = _bind(port, strict)
        self.port: int = self.socket.getsockname()[1]
        self.moved = bool(port) and self.port != port  # somebody else holds the usual port
        self.key: Optional[str] = secrets.token_urlsafe(32) if key else None
        self._app = create_app(workspace, web_dir(), key=self.key, port=self.port, save=save)
        self._server = uvicorn.Server(uvicorn.Config(
            self._app, loop="asyncio", http="h11", ws="none", lifespan="off", access_log=False,
            log_level="warning", log_config=None, server_header=False, proxy_headers=False))

    @property
    def address(self) -> str:
        """Where to enter. With a key this address works exactly once."""
        return f"http://{HOST}:{self.port}/" + (f"?key={self.key}" if self.key else "")

    @property
    def page_seen(self) -> bool:
        """Whether the interface has started up in a browser or window."""
        return self._app.state.page_seen

    def run(self) -> None:
        """Serve until interrupted."""
        self._server.run(sockets=[self.socket])

    def start(self) -> threading.Thread:
        """Serve in the background; returns once requests are answered."""
        thread = threading.Thread(target=self.run, name="server", daemon=True)
        thread.start()
        deadline = time.monotonic() + 15
        while not self._server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("The local server did not start.")
            time.sleep(0.02)
        return thread

    def stop(self) -> None:
        self._server.should_exit = True
