"""The self test of a built copy (``--selftest``)."""

import os
import shutil

from outage_visualisation import selftest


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
