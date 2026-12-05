"""The native window selftest must exercise a shown window and stop its server."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from outage_visualisation.workspace import Workspace


@pytest.fixture()
def desktop(monkeypatch):
    # The GUI backend is installed only for desktop builds, not for the regular test job.
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace())
    path = Path(__file__).resolve().parents[1] / "outage_visualisation" / "desktop.py"
    spec = importlib.util.spec_from_file_location("outage_visualisation._desktop_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_window_selftest_shows_and_closes_the_window(desktop, tmp_path, monkeypatch):
    view = SimpleNamespace(closed=False)
    server = SimpleNamespace(address="http://127.0.0.1:1234/", page_seen=True, stopped=False)
    server.start = lambda: None
    server.stop = lambda: setattr(server, "stopped", True)
    view.destroy = lambda: setattr(view, "closed", True)

    def create_window(*args, **kwargs):
        assert not kwargs.get("hidden", False)
        assert kwargs["focus"] is False
        return view

    desktop.webview.create_window = create_window
    desktop.webview.start = lambda check, args, **kwargs: check(*args)
    monkeypatch.setattr(desktop, "Server", lambda *args, **kwargs: server)
    assert desktop.run(Workspace(tmp_path), selftest=True)
    assert view.closed and server.stopped


def test_window_selftest_fails_and_closes_when_the_page_does_not_load(desktop, monkeypatch):
    view = SimpleNamespace(closed=False)
    view.destroy = lambda: setattr(view, "closed", True)
    moments = iter([0, 46])
    monkeypatch.setattr(desktop.time, "monotonic", lambda: next(moments))
    result = []
    desktop._check(view, SimpleNamespace(page_seen=False), result)
    assert result == [False] and view.closed
