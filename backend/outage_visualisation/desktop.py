"""The program in its own window instead of a browser tab (needs pywebview).

The page gets no bridge into Python; its one extra wish, saving an export, goes through the
local server, which asks the user for the place in a native dialog.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import webview

from .server import Server
from .workspace import Workspace, tighten

TITLE = "GridHorizon – Multi-Year Outage Coordination"


class _Window:
    def __init__(self) -> None:
        self.view = None

    def save(self, filename: str, data: bytes) -> bool:
        """Store an export where the user says. The page never chooses the folder."""
        chosen = self.view.create_file_dialog(webview.FileDialog.SAVE, save_filename=filename)
        if not chosen:
            return False
        Path(chosen if isinstance(chosen, str) else chosen[0]).write_bytes(data)
        return True


def _check(view, server: Server, outcome: list) -> None:
    """Self test: the interface came up in the window."""
    try:
        print("Window self-test: waiting for the interface …", flush=True)
        deadline = time.monotonic() + 45
        while not server.page_seen and time.monotonic() < deadline:
            time.sleep(0.1)
        outcome.append(server.page_seen)
        print(f"Window self-test: interface {'loaded' if server.page_seen else 'not loaded'}; closing the window …", flush=True)
    finally:
        view.destroy()


def run(workspace: Workspace, port: Optional[int] = None, selftest: bool = False) -> bool:
    """Show the window until it is closed. For the self test: whether the page came up."""
    window = _Window()
    server = Server(workspace, port=port, save=window.save)
    outcome: list = []
    try:
        server.start()
        window.view = webview.create_window(TITLE, server.address, width=1440, height=900, min_size=(900, 600),
                                            text_select=True, focus=not selftest)
        storage = workspace.root / "fenster"  # what the web view remembers, the session token included
        storage.mkdir(mode=0o700, exist_ok=True)
        tighten(storage, 0o700)
        webview.start(_check if selftest else None, (window.view, server, outcome) if selftest else None,
                      private_mode=False, storage_path=str(storage))
    finally:
        server.stop()
    return not selftest or outcome == [True]
