"""Start the tool, or write the example files.

    python -m outage_visualisation                      # http://127.0.0.1:8000
    python -m outage_visualisation --examples beispiele # example map and example workbook
"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from .api import create_app
from .demo import demo_map, demo_plan
from .workspace import Workspace

ROOT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="myop-outage-visu", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--workspace", type=Path, default=ROOT / "var", help="where loaded files are kept")
    parser.add_argument("--map", type=Path, help="load this SVG map at start")
    parser.add_argument("--examples", type=Path, help="write example map and workbook into this folder and exit")
    args = parser.parse_args(argv)
    if args.examples:
        args.examples.mkdir(parents=True, exist_ok=True)
        (args.examples / "beispielnetz.svg").write_bytes(demo_map())
        (args.examples / "beispielplan.xlsx").write_bytes(demo_plan())
        print(f"Beispiele geschrieben nach {args.examples}")
        return
    workspace = Workspace(args.workspace)
    if args.map:
        workspace.set_map(args.map.read_bytes(), args.map.name)
    # local only; do not bind to a network address without authentication
    uvicorn.run(create_app(workspace, ROOT / "frontend" / "dist"), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
