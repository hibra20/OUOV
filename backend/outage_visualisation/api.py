"""HTTP interface for the browser. Meant for the local machine only.

Changing requests need the header ``X-Outage-Visualisation-Client``: another web page cannot send it without
a CORS permission, which this server never gives. Unknown host names are refused. Session
key and response headers are in ``security``. Files have no size limit.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__, plan_edit, plan_graph
from .demo import demo_map, demo_plan
from .excel import PlanError, read_plan, write_workbook
from .comparison import compare
from .model import COLOURS, MEASURE_STATUSES, Plan
from .scene import Scene, ViewFilter, compute
from .security import Guard
from .shared_texts import SharedTextsResponse
from .svg_map import MapError
from .svg_structure import graph as map_graph
from .tables import workbook_tables
from .workspace import Workspace, _replace, safe_name
from .myop import DiscussionRequest, MeetingRequest, active_meeting, discuss, start_meeting
from .model import TIMEZONE
from datetime import datetime
from pydantic import BaseModel
from .import_validation import ImportValidation, rejection

_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_EXPORTS = (".svg", ".png", ".xlsx")  # what the interface offers to save


class RowOrder(BaseModel):
    fs_ids: list[str]


def _client(x_outage_visualisation_client: Optional[str] = Header(default=None)) -> None:
    if not x_outage_visualisation_client:
        raise HTTPException(403, "Header X-Outage-Visualisation-Client fehlt.")


def _refuse(plan: Plan) -> None:
    reason = rejection(plan)
    if reason:
        raise PlanError(reason)


def _named(upload: UploadFile, suffix: str) -> str:
    name = safe_name(upload.filename or "datei")
    if not name.lower().endswith(suffix):
        raise HTTPException(422, f"A {suffix} file is expected.")
    return name


def _without_home(path: Path) -> str:
    """For display: the name of the user's home folder is nobody's business."""
    try:
        return str(Path("~") / path.resolve().relative_to(Path.home().resolve()))
    except (ValueError, RuntimeError, OSError):
        return str(path.resolve())


def _without_folders(text: str, data: Path) -> str:
    """A message for the interface names neither the data folder nor the user's home."""
    found = {}
    for folder, name in ((Path.home(), "~"), (data, "<data folder>")):
        for spelling in (str(folder.absolute()), str(folder.resolve())):
            found[spelling] = found[spelling.replace("\\", "\\\\")] = name  # as repr() writes it, too
    for spelling in sorted(found, key=len, reverse=True):
        text = text.replace(spelling, found[spelling])
    return text


def create_app(workspace: Workspace, frontend: Optional[Path] = None, key: Optional[str] = None,
               port: int = 0, save: Optional[Callable[[str, bytes], bool]] = None) -> FastAPI:
    """``save`` is given by the own window, which has no downloads like a browser."""
    # no generated API documentation: its pages load scripts from the internet
    app = FastAPI(title="GridHorizon – Multi-Year Outage Coordination", version=__version__,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=10_000, compresslevel=1)
    app.add_middleware(Guard, key=key, port=port)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.state.page_seen = False

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception) -> JSONResponse:
        """A fault of the program still says what happened; the details go to the log."""
        said = _without_folders(str(error), workspace.root)
        return JSONResponse({"detail": f"Unexpected error in the program ({type(error).__name__}: {said})."}, 500)

    api = APIRouter(prefix="/api", default_response_class=SharedTextsResponse)
    imports = ImportValidation(workspace)

    def need_map():
        if workspace.index is None:
            raise HTTPException(404, workspace.problem or "No network map loaded.")
        return workspace.index

    def map_payload() -> dict:
        index = need_map()
        return {**index.model_dump(exclude={"elements"}), "svg": workspace.svg, "filename": workspace.map_filename,
                "elements": [e.model_dump() for e in index.elements.values()]}

    @api.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "map": workspace.index is not None,
                "plan": workspace.plan is not None, "problem": workspace.problem}

    @api.get("/meta")
    def meta() -> dict:
        app.state.page_seen = True  # only the running interface asks for this
        return {"statuses": list(MEASURE_STATUSES), "colours": COLOURS, "window": save is not None,
                "workspace": _without_home(workspace.root), "problem": workspace.problem}

    if save is not None:
        @api.post("/save", dependencies=[Depends(_client)])
        async def store(name: str, request: Request) -> dict:
            if not safe_name(name).lower().endswith(_EXPORTS):
                raise HTTPException(422, "Only SVG, PNG and Excel files can be saved.")
            data = await request.body()
            return {"saved": await run_in_threadpool(save, safe_name(name), data)}

    # how the user arranged the view; the browser forgets it with the address of each start
    settings_file = workspace.root / "settings.json"

    def settings() -> dict[str, str]:
        try:
            found = json.loads(settings_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in found.items() if isinstance(v, str)} if isinstance(found, dict) else {}

    @api.get("/settings")
    def get_settings() -> dict[str, str]:
        return settings()

    @api.put("/settings", dependencies=[Depends(_client)], status_code=204)
    def put_settings(changes: dict[str, str]) -> None:
        with workspace.lock:
            _replace(settings_file, json.dumps({**settings(), **changes}).encode("utf-8"))

    @api.get("/map")
    def get_map() -> dict:
        return map_payload()

    @api.post("/map", dependencies=[Depends(_client)])
    async def put_map(file: UploadFile = File(...)) -> dict:
        name, data = _named(file, ".svg"), await file.read()
        try:
            # same rule as the check before an import; parsing and locking stay off the event loop
            await run_in_threadpool(workspace.set_map, data, name, _refuse)
        except (MapError, PlanError) as error:
            raise HTTPException(422, str(error)) from error
        return map_payload()

    @api.get("/plan")
    def get_plan() -> Optional[Plan]:
        return workspace.plan

    @api.get("/plan/versions")
    def plan_versions() -> list[dict]:
        history = workspace.root / "history"
        return [{"id": p.name, "name": p.name, "saved_at": datetime.fromtimestamp(p.stat().st_mtime, TIMEZONE).isoformat(),
                 "bytes": p.stat().st_size} for p in sorted(history.iterdir(), reverse=True)
                if p.suffix.lower() == '.xlsx' and p.is_file() and not p.is_symlink()]

    notice_cache: dict[tuple[int, str], dict] = {}

    @api.get("/plan/notices")
    def plan_notices(planning_state: Literal['original', 'myop'] = 'myop') -> dict:
        with workspace.lock:
            if workspace.index is None or workspace.plan is None:
                raise HTTPException(409, "Load a map and plan before reviewing notices.")
            key = (workspace.version, planning_state)
            if key in notice_cache:
                return notice_cache[key]
            if any(version != workspace.version for version, _ in notice_cache):
                notice_cache.clear()
            result = compute(workspace.index, workspace.plan, ViewFilter(planning_state=planning_state))
            answer = {"hints": [h.model_dump() for h in result.hints], "version": workspace.version}
            notice_cache[key] = answer
            return answer

    def compare_file(data: bytes, filename: str, planning_state: str) -> dict:
        with workspace.lock:
            if workspace.index is None or workspace.plan is None:
                raise HTTPException(409, "Load a map and plan before comparing versions.")
            try:
                previous = read_plan(data, filename, workspace.index)
                return {**compare(previous, workspace.plan, planning_state == "myop"), "version": workspace.version}
            except PlanError as error:
                raise HTTPException(422, str(error)) from error

    @api.post("/plan/compare", dependencies=[Depends(_client)])
    async def compare_upload(file: UploadFile = File(...), planning_state: Literal['original', 'myop'] = 'myop') -> dict:
        name, data = _named(file, '.xlsx'), await file.read()
        return await run_in_threadpool(compare_file, data, name, planning_state)

    @api.get("/plan/versions/{identifier}/compare")
    def compare_version(identifier: str, planning_state: Literal['original', 'myop'] = 'myop') -> dict:
        history = (workspace.root / 'history').resolve()
        source = history / identifier
        if source.is_symlink() or source.resolve().parent != history or source.suffix.lower() != '.xlsx' or not source.is_file():
            raise HTTPException(404, "This archived plan is unavailable.")
        return compare_file(source.read_bytes(), identifier, planning_state)

    @api.post("/plan", dependencies=[Depends(_client)])
    async def put_plan(file: UploadFile = File(...)) -> Plan:
        name, data = _named(file, ".xlsx"), await file.read()
        try:
            return await run_in_threadpool(workspace.set_plan, data, name, _refuse)
        except PlanError as error:
            raise HTTPException(422, str(error)) from error

    @api.delete("/plan", dependencies=[Depends(_client)], status_code=204)
    def delete_plan() -> None:
        workspace.clear_plan()

    @api.delete("/workspace", dependencies=[Depends(_client)], status_code=204)
    def reset_workspace() -> None:
        with workspace.lock:
            workspace.reset()
            imports.pending.clear()

    @api.post("/imports/validate/{kind}", dependencies=[Depends(_client)])
    async def validate_import(kind: Literal['map', 'plan'], file: UploadFile = File(...)) -> dict:
        data = await file.read()
        return await run_in_threadpool(imports.check, kind, data, file.filename or 'datei')

    @api.post("/imports/{token}/apply", dependencies=[Depends(_client)])
    def apply_import(token: str) -> dict:
        try:
            kind = imports.apply(token)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        return {'kind': kind, 'map': map_payload(), 'plan': workspace.plan}

    @api.delete("/imports/{token}", dependencies=[Depends(_client)], status_code=204)
    def discard_import(token: str) -> None:
        with workspace.lock:
            imports.pending.pop(token, None)

    def tables(filename: str, data: bytes) -> SharedTextsResponse:
        try:
            # answered directly: large workbooks need not be walked a second time for it
            return SharedTextsResponse({"filename": filename, "sheets": workbook_tables(data)})
        except PlanError as error:
            raise HTTPException(422, str(error)) from error

    @api.get("/plan/table")
    def plan_table() -> SharedTextsResponse:
        stored = workspace.stored_plan()
        if stored is None:
            raise HTTPException(404, "Kein Plan importiert.")
        return tables(*stored)

    @api.post("/table", dependencies=[Depends(_client)])
    async def file_table(file: UploadFile = File(...)) -> SharedTextsResponse:
        data = await file.read()
        return await run_in_threadpool(tables, safe_name(file.filename or "datei"), data)

    @api.get("/plan/editor")
    def plan_editor() -> SharedTextsResponse:
        found = plan_edit.view(workspace)
        if found is None:
            raise HTTPException(404, "Kein Plan importiert.")
        return SharedTextsResponse(found)

    @api.post("/plan/edit", dependencies=[Depends(_client)])
    def edit_plan(request: plan_edit.EditRequest) -> dict:
        try:
            plan, added = plan_edit.apply(workspace, request)
        except plan_edit.Outdated as error:
            raise HTTPException(409, str(error)) from error
        except plan_edit.Refused as refusal:
            return {"saved": False, "message": refusal.message, "added_rows": getattr(refusal, "added", []),
                    "issues": [i.model_dump() for i in refusal.issues]}
        except PlanError as error:
            raise HTTPException(422, str(error)) from error
        imports.pending.clear()  # checked against the state before
        return {"saved": True, "plan": plan, "added_rows": added}

    @api.get("/map/graph")
    def loaded_graph() -> SharedTextsResponse:
        data = workspace.stored_map()
        if data is None:
            raise HTTPException(404, workspace.problem or "No network map loaded.")
        return SharedTextsResponse(map_graph(data))

    @api.post("/graph", dependencies=[Depends(_client)])
    async def file_graph(file: UploadFile = File(...)) -> SharedTextsResponse:
        data = await file.read()
        return SharedTextsResponse(await run_in_threadpool(map_graph, data))

    @api.get("/plan/graph")
    def loaded_plan_graph() -> SharedTextsResponse:
        with workspace.lock:
            stored, drawn, index = workspace.stored_plan(), workspace.stored_map(), workspace.index
            if stored is None:
                raise HTTPException(404, "Kein Plan importiert.")
            issues = workspace.plan.issues
        return SharedTextsResponse(plan_graph.combined(map_graph(drawn), stored[1], index, issues))

    @api.post("/plan/graph", dependencies=[Depends(_client)])
    async def file_plan_graph(file: UploadFile = File(...)) -> SharedTextsResponse:
        data, name = await file.read(), safe_name(file.filename or "datei")
        with workspace.lock:
            drawn, index = workspace.stored_map(), workspace.index
        if drawn is None:
            raise HTTPException(404, "Load a network map first.")

        def build() -> dict:
            return plan_graph.combined(map_graph(drawn), data, index, plan_graph.issues_of(data, name, index))
        try:
            return SharedTextsResponse(await run_in_threadpool(build))
        except PlanError as error:
            raise HTTPException(422, str(error)) from error

    @api.post("/demo", dependencies=[Depends(_client)])
    def load_demo() -> dict:
        with workspace.lock:
            workspace.reset()  # what was loaded is copied to history first
            workspace.set_map(demo_map(), "example-network.svg")
            workspace.set_plan(demo_plan(), "example-plan.xlsx")
            imports.pending.clear()
            return map_payload()

    @api.post("/scene", dependencies=[Depends(_client)])
    def scene(view: ViewFilter) -> Scene:
        index = need_map()
        if workspace.plan is None:
            raise HTTPException(404, "Kein Plan importiert.")
        if view.start and view.end and view.end < view.start:
            raise HTTPException(422, "The end of the time window is before its start.")
        return compute(index, workspace.plan, view)

    @api.get("/template.xlsx")
    def template() -> Response:
        return Response(write_workbook(need_map()), media_type=_XLSX,
                        headers={"Content-Disposition": 'attachment; filename="gridhorizon-plan-template.xlsx"'})

    def modify(change) -> Plan:
        try:
            return workspace.update_myop(change)
        except ValueError as error:
            raise HTTPException(409, str(error)) from error

    @api.post("/myop/meetings", dependencies=[Depends(_client)])
    def meeting(request: MeetingRequest) -> Plan:
        return modify(lambda plan: start_meeting(plan, request))

    @api.post("/myop/meetings/{identifier}/end", dependencies=[Depends(_client)])
    def end_meeting(identifier: str) -> Plan:
        def finish(plan):
            active_meeting(plan, identifier).ended_at = datetime.now(TIMEZONE)
        return modify(finish)

    @api.post("/myop/discussion", dependencies=[Depends(_client)])
    def discussion(request: DiscussionRequest) -> Plan:
        return modify(lambda plan: discuss(plan, request))

    @api.put("/myop/order", dependencies=[Depends(_client)])
    def order(request: RowOrder) -> Plan:
        def reorder(plan):
            if len(set(request.fs_ids)) != len(request.fs_ids) or set(request.fs_ids) != {m.fs_id for m in plan.measures}:
                raise ValueError("The row order must contain each FS ID exactly once.")
            plan.row_order = request.fs_ids
        return modify(reorder)

    @api.get("/plan.xlsx")
    def export_plan() -> Response:
        try:
            with workspace.lock:
                data = workspace.export_plan()
                filename = workspace.plan.filename
            return Response(data, media_type=_XLSX,
                            headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(filename)})
        except ValueError as error:
            raise HTTPException(404, str(error)) from error

    app.include_router(api)
    if frontend and (frontend / "index.html").exists():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return app
