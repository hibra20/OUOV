"""Start the tool, or write the example files.

    python -m outage_visualisation                      # opens it in the browser
    python -m outage_visualisation --window             # opens it in its own window
    python -m outage_visualisation --examples beispiele # example map and example workbook
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

from .demo import demo_map, demo_plan
from .offline import forbid_network
from .places import NAME, data_dir
from .server import PORT, Server
from .workspace import Workspace


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="GridHorizon", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--browser", action="store_true", help="open in the default browser")
    how.add_argument("--window", action="store_true", help="open in an own window")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--workspace", type=Path, help="where loaded files are kept")
    parser.add_argument("--map", type=Path, help="load this SVG map at start")
    parser.add_argument("--examples", type=Path, help="write example map and workbook into this folder and exit")
    parser.add_argument("--no-browser", action="store_true", help="only serve; print the address")
    parser.add_argument("--dev", action="store_true", help="port 8000 without key, for the development server")
    parser.add_argument("--selftest", action="store_true", help="check that this copy works, then exit")
    return parser.parse_args(argv)


def _keep_output(folder: Path) -> None:
    """A program without a console has nowhere to write; keep it in a file."""
    if sys.stdout is None or sys.stderr is None:
        folder.mkdir(parents=True, exist_ok=True)
        log = open(folder / "protokoll.txt", "w", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log


def _system_libraries() -> None:
    """On Linux the packaged program brings its own libraries; the browser it opens must not get them."""
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        os.environ.pop("LD_LIBRARY_PATH", None)
        if original is not None:
            os.environ["LD_LIBRARY_PATH"] = original


def _in_browser(server: Server, announce: bool, console: bool) -> None:
    server.start()
    if announce:
        webbrowser.open(server.address)
    if not console and sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None, "Das Werkzeug läuft jetzt im Browser.\n\nMit OK wird es beendet.", NAME, 0x40)
    else:
        print(f"{NAME} läuft. Adresse (gilt einmal):\n  {server.address}\n"
              "Zum Beenden dieses Fenster schließen oder Strg+C drücken.", flush=True)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    server.stop()


def main(argv: list[str] | None = None) -> None:
    args = _arguments(argv)
    console = sys.stdout is not None
    if args.examples:
        args.examples.mkdir(parents=True, exist_ok=True)
        (args.examples / "beispielnetz.svg").write_bytes(demo_map())
        (args.examples / "beispielplan.xlsx").write_bytes(demo_plan())
        print(f"Beispiele geschrieben nach {args.examples}")
        return
    _system_libraries()
    forbid_network()
    if args.selftest:
        from .selftest import run

        _keep_output(Path(tempfile.gettempdir()) / NAME)
        sys.exit(run(window=args.window))
    folder = args.workspace or data_dir()
    _keep_output(folder)
    workspace = Workspace(folder)
    if args.map:
        workspace.set_map(args.map.read_bytes(), args.map.name)
    if args.dev:
        Server(workspace, port=8000, key=False).run()
        return
    # a packaged program is a window program unless asked otherwise; the Linux package has no window
    packaged_window = getattr(sys, "frozen", False) and not sys.platform.startswith("linux")
    if args.window or (packaged_window and not (args.browser or args.no_browser)):
        try:
            from . import desktop

            desktop.run(workspace, port=args.port)
            return
        except Exception as error:  # no web view on this machine: the browser still works
            print(f"Eigenes Fenster nicht möglich ({error}); öffne den Browser.", file=sys.stderr)
    server = Server(workspace, port=args.port)
    _in_browser(server, announce=not args.no_browser, console=console)


if __name__ == "__main__":
    main()
