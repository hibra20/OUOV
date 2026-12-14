"""Regression tests for the points of the security audit: access, meeting history and the
cost of files written by somebody else. No file is refused or cut for its size."""

import http.client
import io
import re
import socket
import sys
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment

from .conftest import fs, workbook
from .test_api import local, upload
from .test_edit import planned, saved as saved_, table, value
from outage_visualisation import peers, scene, svg_map, svg_structure
from outage_visualisation.api import create_app
from outage_visualisation.demo import demo_plan, drawing
from outage_visualisation.excel import read_plan
from outage_visualisation.model import DiscussionEntry, Measure, Meeting, Plan
from outage_visualisation.myop import check_records, differences, merge_existing
from outage_visualisation.myop_excel import export
from outage_visualisation.server import Server
from outage_visualisation.svg_map import Element, MapIndex, load_map
from outage_visualisation.tables import workbook_tables
from outage_visualisation.workspace import Workspace

CLIENT = {"X-Outage-Visualisation-Client": "1"}
ROOT = Path(__file__).resolve().parents[2]
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def quickly(seconds, action):
    started = time.monotonic()
    result = action()
    assert time.monotonic() - started < seconds
    return result


def saved(book) -> bytes:
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def changed_part(data: bytes, name: str, change) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.namelist():
            content = old.read(item)
            new.writestr(item, change(content.decode("utf-8")).encode("utf-8") if item == name else content)
    return out.getvalue()


def unpacked(data: bytes) -> int:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return sum(item.file_size for item in archive.infolist())


# -- access from other users of the computer -------------------------------------------

def test_a_forwarded_header_does_not_replace_the_address_that_is_checked(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(peers, "same_user", lambda peer, own: bool(seen.append(tuple(peer))))
    server = Server(Workspace(tmp_path), port=0)
    thread = server.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
        connection.request("GET", f"/?key={server.key}", headers={"X-Forwarded-For": "127.0.0.1"})
        assert connection.getresponse().status == 401
        connection.close()
    finally:
        server.stop()
        thread.join(10)
    assert seen and seen[0][0] == "127.0.0.1" and seen[0][1] != 0


def test_a_connection_the_system_does_not_list_is_not_the_same_user(tmp_path, monkeypatch):
    table = tmp_path / "tcp"
    table.write_text("header\n", encoding="ascii")
    monkeypatch.setattr(peers.sys, "platform", "linux")
    monkeypatch.setattr(peers, "_TABLES", (str(table),))
    assert not peers.same_user(("127.0.0.1", 5), ("127.0.0.1", 6))
    monkeypatch.setattr(peers, "_TABLES", (str(tmp_path / "missing"),))
    assert peers.same_user(("127.0.0.1", 5), ("127.0.0.1", 6))  # nothing to ask


def test_the_powershell_start_runs_no_python_from_the_drive_root():
    assert "$env:SystemDrive" not in (ROOT / "start.ps1").read_text(encoding="utf-8")


def test_every_start_listens_on_a_port_of_its_own(tmp_path):
    ports = []
    for _ in range(6):
        server = Server(Workspace(tmp_path))
        ports.append(server.port)
        server.socket.close()
        assert not server.moved
    assert len(set(ports)) > 1 and all(20000 <= p < 32768 for p in ports)


def test_view_settings_outlast_the_address_of_one_start(tmp_path):
    first = TestClient(create_app(Workspace(tmp_path)), base_url="http://127.0.0.1")
    assert first.get("/api/settings").json() == {}
    assert first.put("/api/settings", json={"a": "1", "b": "2"}).status_code == 403  # not from the interface
    assert first.put("/api/settings", json={"a": "1", "b": "2"}, headers=CLIENT).status_code == 204
    assert first.put("/api/settings", json={"b": "3"}, headers=CLIENT).status_code == 204
    again = TestClient(create_app(Workspace(tmp_path)), base_url="http://127.0.0.1")
    assert again.get("/api/settings").json() == {"a": "1", "b": "3"}
    (tmp_path / "settings.json").write_text("[not settings", encoding="utf-8")
    assert again.get("/api/settings").json() == {}


def test_cookies_of_earlier_starts_are_removed_and_those_of_running_copies_stay(tmp_path):
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        running = other.getsockname()[1]
        with socket.socket() as gone:
            gone.bind(("127.0.0.1", 0))
            stale = gone.getsockname()[1]
        app = create_app(Workspace(tmp_path), key="k" * 20, port=1234)
        client = TestClient(app, base_url="http://127.0.0.1", follow_redirects=False)
        answer = client.get(f"/?key={'k' * 20}", headers={
            "cookie": f"ov_session_{stale}=x; ov_session_{running}=y; ov_session_99999999=z; other=1"})
    assert answer.status_code == 303
    removed = {c.split("=")[0] for c in answer.headers.get_list("set-cookie") if "Max-Age=0" in c}
    assert removed == {f"ov_session_{stale}", "ov_session_99999999"}


# -- meeting history --------------------------------------------------------------------

@pytest.fixture()
def discussed(tmp_path):
    """A plan with one confirmed change of an ended meeting."""
    workspace = Workspace(tmp_path)
    client = TestClient(create_app(workspace), base_url="http://127.0.0.1")
    client.post("/api/demo", headers=CLIENT)
    plan = client.post("/api/myop/meetings", headers=CLIENT, json={
        "date": "2027-03-03", "title": "MYOP March", "modified_by": "Anna Example", "participants": "Anna"}).json()
    meeting = plan["meetings"][-1]["id"]
    m = next(m for m in plan["measures"] if m["type"] == "FS")
    move = lambda value: (datetime.fromisoformat(value) + timedelta(days=8)).isoformat()
    answer = client.post("/api/myop/discussion", headers=CLIENT, json={
        "meeting_id": meeting, "kind": "confirmed", "comment": "agreed",
        "changes": [{"fs_id": m["fs_id"], "revision": 0, "start": move(m["start"]), "end": move(m["end"])}]})
    assert answer.status_code == 200, answer.text
    assert client.post(f"/api/myop/meetings/{meeting}/end", headers=CLIENT).status_code == 200
    return workspace, m["fs_id"]


def without_measure(previous: Plan, fs_id: str) -> Plan:
    incoming = previous.model_copy(deep=True)
    incoming.measures = [m for m in incoming.measures if m.fs_id != fs_id]
    incoming.discussion_history = [e for e in incoming.discussion_history if e.fs_id != fs_id]
    return incoming


def test_a_reused_entry_id_cannot_add_to_an_ended_meeting(discussed):
    workspace, fs_id = discussed
    previous = workspace.plan
    event = next(e for e in previous.discussion_history if e.fs_id == fs_id and e.kind == "confirmed")
    incoming = without_measure(previous, fs_id)
    other = next(m for m in incoming.measures if m.type == "FS")
    incoming.discussion_history.append(event.model_copy(update={
        "fs_id": other.fs_id, "project_id": other.project_id, "comment": "forged"}))
    with pytest.raises(ValueError):
        merge_existing(incoming, previous)


def test_an_ended_meeting_cannot_be_rewritten_or_reopened_through_dropped_entries(discussed):
    workspace, fs_id = discussed
    previous = workspace.plan
    renamed = without_measure(previous, fs_id)
    renamed.meetings[0].title = "rewritten"
    with pytest.raises(ValueError):
        merge_existing(renamed, previous)
    reopened = without_measure(previous, fs_id)
    reopened.meetings[0].ended_at = None
    merge_existing(reopened, previous)
    assert reopened.meetings[0].ended_at == previous.meetings[0].ended_at


def test_discussed_dates_without_a_meeting_are_archived(discussed):
    workspace, _ = discussed
    workspace.plan.meetings = []
    history = workspace.root / "history"
    before = set(history.glob("*MYOP-*"))
    workspace.clear_plan()
    assert set(history.glob("*MYOP-*")) - before


def test_discussed_dates_need_a_history_entry_also_without_revision(discussed):
    workspace, _ = discussed
    plan = workspace.plan.model_copy(deep=True)
    m = next(m for m in plan.measures if m.type == "FS" and not m.revision)
    m.myop_start, m.myop_end = m.start + timedelta(days=1), m.end + timedelta(days=1)
    with pytest.raises(ValueError):
        check_records(plan)


# -- the cost of a workbook --------------------------------------------------------------

def test_a_very_high_row_number_costs_no_more_than_the_rows_there_are(index):
    data = workbook([fs("A-1", "SK-380-DEMO0001")])
    plain = read_plan(data, "a.xlsx", index)
    assert len(plain.measures) == 1
    far = changed_part(data, "xl/worksheets/sheet1.xml", lambda xml: xml.replace(
        "</sheetData>", '<row r="30000000"/></sheetData>').replace('<dimension ref="A1:G2"/>', ""))
    again = quickly(2, lambda: read_plan(far, "a.xlsx", index, imported_at=plain.imported_at))
    assert [m.model_dump() for m in again.measures] == [m.model_dump() for m in plain.measures]
    quickly(2, lambda: workbook_tables(far))


def test_the_table_view_does_not_pad_every_row_to_the_widest():
    book = Workbook()
    sheet = book.active
    sheet.append(["a"])
    sheet.append(["b"])
    sheet.cell(3, 16384, "far")
    table = workbook_tables(saved(book))[0]
    assert len(table["headers"]) == 16384 and table["rows"][0] == [2, ["b"]]


def with_extra_sheet(build) -> bytes:
    book = load_workbook(io.BytesIO(demo_plan()))
    build(book.create_sheet("Extra"))
    return saved(book)


def exported_extra(data: bytes, plan) -> tuple[int, "object"]:
    out = export(data, plan)
    with zipfile.ZipFile(io.BytesIO(out)) as archive:
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        number = [s.get("name") for s in book.iter(f"{{{NS}}}sheet")].index("Extra") + 1
        xml = archive.read(f"xl/worksheets/sheet{number}.xml")
    return len(xml), ET.fromstring(xml)


def test_a_large_merged_range_is_kept_without_building_its_cells(plan):
    def build(sheet):
        sheet["A1"] = "title"
        sheet.merge_cells("A1:B2")
    data = with_extra_sheet(build)
    data = changed_part(data, f"xl/worksheets/sheet{len(load_workbook(io.BytesIO(data)).sheetnames)}.xml",
                        lambda xml: xml.replace('ref="A1:B2"', 'ref="A1:Z20000"'))
    size, root = exported_extra(data, plan.model_copy(deep=True))
    assert size < 3000
    assert [m.get("ref") for m in root.iter(f"{{{NS}}}mergeCell")] == ["A1:Z20000"]


def test_a_link_over_a_range_stays_one_link(plan):
    def build(sheet):
        sheet["A1"] = "title"
        sheet["A1"].hyperlink = "https://example.org/"
    data = with_extra_sheet(build)
    number = len(load_workbook(io.BytesIO(data)).sheetnames)
    data = changed_part(data, f"xl/worksheets/sheet{number}.xml",
                        lambda xml: xml.replace('ref="A1" ', 'ref="A1:Z2000" '))
    size, root = exported_extra(data, plan.model_copy(deep=True))
    assert size < 3000
    assert [link.get("ref") for link in root.iter(f"{{{NS}}}hyperlink")] == ["A1:Z2000"]


def test_a_comment_over_a_range_does_not_build_its_cells(plan):
    def build(sheet):
        sheet["A1"] = "title"
        sheet["A1"].comment = Comment("note", "somebody")
    data = with_extra_sheet(build)
    data = changed_part(data, "xl/comments/comment1.xml", lambda xml: xml.replace('ref="A1"', 'ref="A1:Z2000"'))
    size, _ = exported_extra(data, plan.model_copy(deep=True))
    assert size < 3000


def test_a_text_that_many_cells_share_is_written_once(index):
    long = "shared words " * 800
    rows = [fs(f"A-{n}", "SK-380-DEMO0001") + [None, None, long] for n in range(100)]
    data = workbook(rows)
    plan = read_plan(data, "a.xlsx", index)
    out = export(data, plan)
    assert unpacked(out) < len(long) * 20
    again = read_plan(out, "a.xlsx", index, imported_at=plan.imported_at)
    assert again.measures[0].reason == plan.measures[0].reason and len(again.measures) == 100


# -- the cost of a map -------------------------------------------------------------------

def long_circuit(name_length=5000) -> bytes:
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    root = ET.fromstring(drawing())
    for node in root.iter():
        if node.get("data-type") == "SK":
            node.set("data-operator", "O" * name_length)
            node.set("data-name", "N" * name_length)
    return ET.tostring(root)


def test_inherited_texts_are_not_repeated_for_every_part(tmp_path):
    workspace = Workspace(tmp_path)
    data = long_circuit()
    workspace.set_map(data, "a.svg")
    client = TestClient(create_app(workspace), base_url="http://127.0.0.1")
    answer = client.get("/api/map")
    body = answer.json()
    texts, body = body["$texts"], body["$data"]
    elements = body["elements"]
    circuits = [e for e in elements if e["type"] == "SK"]
    # one copy per circuit element itself, plus the drawing and the shared list
    assert len(answer.content) < len(data) + (2 * len(circuits) + 2) * 5000 + len(elements) * 600
    parts = [e for e in elements if e["type"] != "SK" and e["circuit"]]
    assert parts and all("N" * 100 not in e["name"] for e in parts)
    assert any(isinstance(e["operator"], dict) and texts[e["operator"]["$t"]] == "O" * 5000 for e in parts)
    # the list of equipment in the template names the operator in every row, and stores it once
    assert unpacked(client.get("/api/template.xlsx").content) < 150_000


def nested_shadows(depth: int) -> bytes:
    inner = '<g id="x" data-type="SK" data-code="C"/>'
    return ('<svg xmlns="http://www.w3.org/2000/svg">' + '<g class="shadow">' * depth + inner
            + "</g>" * depth + "</svg>").encode()


def test_diagnostics_of_deeply_nested_groups_stay_linear():
    quickly(2, lambda: svg_structure.warnings(nested_shadows(12000)))


def test_a_warning_does_not_list_every_busbar():
    buses = "".join(f'<g id="b{n}" data-type="SS" data-code="BUS-{n}" data-voltage="380"><path d="M0 0L1 1"/></g>'
                    for n in range(300))
    data = (f'<svg xmlns="http://www.w3.org/2000/svg"><g id="u" data-type="UA" data-code="STATION">{buses}</g>'
            '<g id="k" data-type="SK" data-code="C" data-voltage="380"><g id="s" data-type="SKZ" data-code="S" '
            'data-circuit="k" data-from="STATION" data-to="STATION"><path d="M0 0L1 1"/></g></g></svg>').encode()
    fixes = [i.fix for i in svg_structure.warnings(data) if i.fix and "BUS-0" in i.fix]
    assert fixes and all(len(f) < 200 for f in fixes)


def test_many_parallel_circuits_give_one_hint_instead_of_one_per_pair():
    elements = {s: Element(id=s, type="UA", code=s, name=s) for s in ("a", "b")}
    in_view = []
    for n in range(60):
        key = f"c{n}"
        elements[key] = Element(id=key, type="SK", code=key, name=key, voltage=380, circuit=key, stations=["a", "b"])
        measure = Measure(id=f"M{n}", type="FS", start=datetime(2027, 3, 1), end=datetime(2027, 3, 5),
                          status="Confirmed", targets=[])
        in_view.append((n, measure, [key]))
    index = MapIndex(title="t", schema_id="s", line_width=1, elements=elements)
    hints = [h for h in scene._network_hints(index, in_view) if h.kind == "parallel_circuits"]
    assert len(hints) == 1 and len(hints[0].element_ids) == 60 and len(hints[0].measure_ids) == 60


# -- answers, edits and messages ----------------------------------------------------------

def test_a_long_text_is_in_an_answer_once(tmp_path):
    long = "why " * 2000
    workspace = Workspace(tmp_path)
    client = TestClient(create_app(workspace), base_url="http://127.0.0.1")
    workspace.set_map(drawing(), "a.svg")
    rows = [fs(f"A-{n}", "SK-380-DEMO0001") + [None, None, long] for n in range(40)]
    workspace.set_plan(workbook(rows), "p.xlsx")
    for path in ("/api/plan", "/api/plan/table", "/api/plan/editor"):
        answer = client.get(path)
        assert len(answer.content) < 4 * len(long) + 40 * 3000, path
        body = answer.json()
        assert long.strip() in (text.strip() for text in body["$texts"]) and "$data" in body, path
    assert "$texts" not in client.get("/api/meta").json()


def test_an_unexpected_fault_does_not_name_the_users_folders(tmp_path, monkeypatch):
    workspace = Workspace(tmp_path)
    client = TestClient(create_app(workspace), base_url="http://127.0.0.1", raise_server_exceptions=False)

    def fail():
        raise OSError(f"cannot open {Path.home() / 'secret' / 'x'} or {tmp_path / 'plan.xlsx'}")

    monkeypatch.setattr(workspace, "clear_plan", fail)
    detail = client.delete("/api/plan", headers=CLIENT).json()["detail"]
    assert "OSError" in detail and str(Path.home()) not in detail and str(tmp_path) not in detail


def measures_of(workspace):
    return load_workbook(io.BytesIO(workspace.stored_plan()[1]))["Measures"]


def test_a_text_that_reads_like_a_formula_stays_a_text_in_a_copied_row(tmp_path):
    client = planned(tmp_path)
    view = table(client)
    saved_(client, view, cells=[(2, "Discussed Start", "02.03.2027 07:00"),
                                (2, "Discussed End", "06.03.2027 18:00")], by="=1+1")
    view = table(client)
    saved_(client, view, added=[{title: value(view, 2, title)
                                 for title in ("Measure_ID", "Type", "Circuit_ID", "Start", "End", "Status")}])
    sheet_now = load_workbook(io.BytesIO(Workspace(tmp_path).stored_plan()[1]))["Measures"]
    assert not [c.coordinate for row_ in sheet_now.iter_rows() for c in row_ if c.data_type == "f"]


def test_a_deleted_row_takes_its_comments_along(tmp_path):
    book = load_workbook(io.BytesIO(workbook([fs("FS-1", "SK-380-DEMO0001"), fs("FS-2", "SK-380-DEMO0002")])))
    book["Measures"]["A2"].comment = Comment("confidential", "somebody")
    client = local(tmp_path)
    assert upload(client, "/api/map", "a.svg", drawing()).status_code == 200
    assert upload(client, "/api/plan", "p.xlsx", saved(book)).status_code == 200
    saved_(client, table(client), deleted=[2])
    stored = load_workbook(io.BytesIO(Workspace(tmp_path).stored_plan()[1]))["Measures"]
    assert stored["A2"].value is None and stored["A2"].comment is None


def test_the_check_names_further_original_reports_of_a_file(discussed, plan):
    workspace, fs_id = discussed
    previous = workspace.plan
    incoming = previous.model_copy(deep=True)
    original = next(e for e in incoming.discussion_history if e.fs_id == fs_id and e.kind == "original")
    incoming.discussion_history.append(original.model_copy(update={"id": "another", "comment": "not so"}))
    assert any("history entries" in note for note in differences(incoming, previous))
    assert not any("history entries" in note for note in differences(plan.model_copy(deep=True), None))


def test_the_summary_keeps_every_project_of_a_very_long_meeting(plan):
    changed = plan.model_copy(deep=True)
    changed.meetings = [Meeting(id="m", date=date(2027, 3, 3), title="T", modified_by="A", participants="")]
    ids = [f"PROJECT-{n:05d}" for n in range(4000)]
    changed.discussion_history += [DiscussionEntry(
        id=f"e{n}", project_id=i, meeting_id="m", meeting_date=date(2027, 3, 3), recorded_at=changed.imported_at,
        modified_by="A", kind="comment", comment="c") for n, i in enumerate(ids)]
    summary = load_workbook(io.BytesIO(export(demo_plan(), changed)))["MYOP Meeting Summary"]
    column = [c.value for c in summary[1]].index("Projects")
    found = [name for row_ in summary.iter_rows(min_row=2, values_only=True) if row_[column]
             for name in row_[column].split(", ")]
    assert found == ids


def test_an_entry_with_only_old_dates_does_not_break_the_export(plan):
    changed = plan.model_copy(deep=True)
    changed.meetings = [Meeting(id="m", date=date(2027, 3, 3), title="T", modified_by="A", participants="")]
    changed.discussion_history.append(DiscussionEntry(
        id="half", fs_id=changed.measures[0].fs_id, meeting_id="m", meeting_date=date(2027, 3, 3),
        recorded_at=changed.imported_at, modified_by="A", kind="proposal",
        previous_start=changed.imported_at, previous_end=changed.imported_at, comment="half"))
    export(demo_plan(), changed)


def test_the_drawing_layer_is_only_taken_from_its_place():
    root = re.sub(r'<g id="highlights"\s*(/>|>\s*</g>)', "", drawing().decode("utf-8"))
    assert "highlights" not in root
    svg, _ = load_map(root.replace("</svg>", '<defs><g id="highlights"/></defs></svg>').encode("utf-8"))
    assert 'id="highlights"' not in svg
    svg, _ = load_map(root.replace("</svg>", '<g id="highlights"/></svg>').encode("utf-8"))
    assert 'id="highlights"' in svg


def test_a_circuit_reaching_very_many_stations_loads_in_linear_time():
    elements = {"k": Element(id="k", type="SK", code="k", name="k", circuit="k")}
    ends = {}
    for n in range(15000):
        elements[f"u{n}"] = Element(id=f"u{n}", type="UA", code=f"u{n}", name="")
        elements[f"b{n}"] = Element(id=f"b{n}", type="SS", code=f"b{n}", name="", parent=f"u{n}")
    for n in range(14999):
        elements[f"z{n}"] = Element(id=f"z{n}", type="SKZ", code=f"z{n}", name="", parent="k", circuit="k")
        ends[f"z{n}"] = [f"b{n}", f"b{n + 1}"]
    quickly(3, lambda: svg_map._connect(elements, ends))
    assert len(elements["k"].stations) == 15000 and elements["z0"].stations == ["u0", "u1"]
