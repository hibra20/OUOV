"""The self test of a built copy (``--selftest``)."""

import os
import shutil
import sys
from types import SimpleNamespace

import pytest

import outage_visualisation
from outage_visualisation import selftest


@pytest.mark.parametrize("loaded", [True, False])
def test_window_selftest_always_cancels_its_stack_dump_deadline(monkeypatch, loaded):
    events = []

    class Server:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def stop(self):
            pass

    monkeypatch.setattr(selftest, "Server", Server)
    monkeypatch.setattr(selftest, "_http", lambda server: None)
    monkeypatch.setattr(selftest.faulthandler, "dump_traceback_later",
                        lambda seconds, **kwargs: events.append((seconds, kwargs)))
    monkeypatch.setattr(selftest.faulthandler, "cancel_dump_traceback_later", lambda: events.append("cancel"))
    desktop = SimpleNamespace(run=lambda *a, **k: loaded)
    monkeypatch.setattr(outage_visualisation, "desktop", desktop, raising=False)
    monkeypatch.setitem(sys.modules, "outage_visualisation.desktop", desktop)
    assert selftest.run(window=True) == (0 if loaded else 1)
    assert events == [(90, {"exit": True}), "cancel"]


def test_a_file_the_web_view_still_holds_does_not_fail_the_self_test(monkeypatch):
    # Windows: WebView2 keeps files open for a moment after its window closed. Deleting them
    # is refused, and so is the change of rights with which Python 3.13 tries to force it.
    held: list[str] = []
    rmtree, chmod = shutil.rmtree, os.chmod

    def holds_a_file(server):
        path = server.workspace.root / "gesperrt.tmp"
        path.write_text("x")
        held.append(str(path))

    def refusing_rmtree(path, ignore_errors=False, *, onerror=None, onexc=None, dir_fd=None):
        if held and held[0].startswith(str(path)):
            if ignore_errors:
                return
            if onexc:
                onexc(os.unlink, held[0], PermissionError(32, "being used by another process", held[0]))
        return rmtree(path, ignore_errors=ignore_errors, onerror=onerror, onexc=onexc, dir_fd=dir_fd)

    def refusing_chmod(path, *args, **kwargs):
        if str(path) in held:
            raise PermissionError(5, "Access is denied", str(path))
        return chmod(path, *args, **kwargs)

    monkeypatch.setattr(selftest, "_http", holds_a_file)
    monkeypatch.setattr(selftest.time, "sleep", lambda seconds: None)  # no waiting for the web view
    monkeypatch.setattr(shutil, "rmtree", refusing_rmtree)
    monkeypatch.setattr(os, "chmod", refusing_chmod)
    try:
        assert selftest.run() == 0
    finally:
        monkeypatch.undo()
        if held:
            rmtree(os.path.dirname(held[0]), ignore_errors=True)
