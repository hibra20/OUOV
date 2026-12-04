"""HTTP interface for the browser. Meant for the local machine only.

Changing requests need the header ``X-Outage-Visualisation-Client``: another web page cannot send it without
a CORS permission, which this server never gives. Unknown host names are refused.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Response, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .demo import demo_map, demo_plan
from .excel import PlanError, write_workbook
from .model import COLOURS, MEASURE_STATUSES, Plan
from .scene import Scene, ViewFilter, compute
from .svg_map import MapError
from .workspace import Workspace

MAX_MAP = 30 * 1024 * 1024
MAX_PLAN = 10 * 1024 * 1024
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _client(x_outage_visualisation_client: Optional[str] = Header(default=None)) -> None:
    if not x_outage_visualisation_client:
        raise HTTPException(403, "Header X-Outage-Visualisation-Client fehlt.")


async def _read(upload: UploadFile, limit: int) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Die Datei ist größer als {limit // (1024 * 1024)} MB.")
    return data


def create_app(workspace: Workspace, frontend: Optional[Path] = None) -> FastAPI:
    app = FastAPI(title="MYOP-Outage-Visu (Outage Visualisation)", version=__version__)
    app.add_middleware(GZipMiddleware, minimum_size=10_000)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    api = APIRouter(prefix="/api")

    def need_map():
        if workspace.index is None:
            raise HTTPException(404, workspace.problem or "Keine Netzkarte geladen.")
        return workspace.index

    def map_payload() -> dict:
        index = need_map()
        return {**index.model_dump(exclude={"elements"}), "svg": workspace.svg,
                "elements": [e.model_dump() for e in index.elements.values()]}

    @api.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "map": workspace.index is not None,
                "plan": workspace.plan is not None, "problem": workspace.problem}

    @api.get("/meta")
    def meta() -> dict:
        return {"statuses": list(MEASURE_STATUSES), "colours": COLOURS}

    @api.get("/map")
    def get_map() -> dict:
        return map_payload()

    @api.post("/map", dependencies=[Depends(_client)])
    async def put_map(file: UploadFile = File(...)) -> dict:
        try:
            workspace.set_map(await _read(file, MAX_MAP), file.filename or "karte.svg")
        except (MapError, PlanError) as error:
            raise HTTPException(422, str(error)) from error
        return map_payload()

    @api.get("/plan")
    def get_plan() -> Optional[Plan]:
        return workspace.plan

    @api.post("/plan", dependencies=[Depends(_client)])
    async def put_plan(file: UploadFile = File(...)) -> Plan:
        try:
            return workspace.set_plan(await _read(file, MAX_PLAN), file.filename or "plan.xlsx")
        except PlanError as error:
            raise HTTPException(422, str(error)) from error

    @api.delete("/plan", dependencies=[Depends(_client)], status_code=204)
    def delete_plan() -> None:
        workspace.clear_plan()

    @api.post("/demo", dependencies=[Depends(_client)])
    def load_demo() -> dict:
        workspace.clear_plan()
        workspace.set_map(demo_map(), "beispielnetz.svg")
        workspace.set_plan(demo_plan(), "beispielplan.xlsx")
        return map_payload()

    @api.post("/scene")
    def scene(view: ViewFilter) -> Scene:
        index = need_map()
        if workspace.plan is None:
            raise HTTPException(404, "Kein Plan importiert.")
        if view.start and view.end and view.end < view.start:
            raise HTTPException(422, "Das Ende des Zeitfensters liegt vor dem Beginn.")
        return compute(index, workspace.plan, view)

    @api.get("/template.xlsx")
    def template() -> Response:
        return Response(write_workbook(need_map()), media_type=_XLSX,
                        headers={"Content-Disposition": 'attachment; filename="outage-visualisation-planvorlage.xlsx"'})

    app.include_router(api)
    if frontend and (frontend / "index.html").exists():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return app
