"""Regression tests for the points of the security audit: access, meeting history and the
cost of files written by somebody else. No file is refused or cut for its size."""

import http.client
import io
import sys
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment

from .conftest import fs, workbook
from outage_visualisation import peers, scene, svg_structure
from outage_visualisation.api import create_app
from outage_visualisation.demo import demo_plan, drawing
from outage_visualisation.excel import read_plan
from outage_visualisation.model import Measure, Plan
from outage_visualisation.myop import check_records, merge_existing
from outage_visualisation.myop_excel import export
from outage_visualisation.server import Server, usual_port
from outage_visualisation.svg_map import Element, MapIndex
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


def test_every_installation_has_its_own_port_and_keeps_it(tmp_path):
    for name in "abcd":
        (tmp_path / name).mkdir()
    ports = [usual_port(tmp_path / name) for name in "abcd"]
    assert [usual_port(tmp_path / name) for name in "abcd"] == ports
    assert len(set(ports)) > 1 and all(20000 <= p < 60000 for p in ports)
    (tmp_path / "a" / "port").write_text("80", encoding="ascii")  # not one of ours
    assert 20000 <= usual_port(tmp_path / "a") < 60000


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
    elements = body["elements"]
    circuits = [e for e in elements if e["type"] == "SK"]
    # one copy per circuit element itself, plus the drawing and the shared list
    assert len(answer.content) < len(data) + (2 * len(circuits) + 2) * 5000 + len(elements) * 600
    parts = [e for e in elements if e["type"] != "SK" and e["circuit"]]
    assert parts and all("N" * 100 not in e["name"] for e in parts)
    assert any(body["texts"][e["operator_ref"]] == "O" * 5000 for e in parts if e.get("operator_ref") is not None)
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
