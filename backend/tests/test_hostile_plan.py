"""Workbooks that must not damage what is stored (security audit 2026-12-04, points 1 to 9)."""

import io
import os
import zipfile
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from xml.etree import ElementTree as ET

import pytest
from defusedxml.ElementTree import fromstring
from openpyxl import load_workbook

from outage_visualisation import myop_excel
from outage_visualisation.demo import demo_plan
from outage_visualisation.excel import PlanError, read_plan, write_workbook
from outage_visualisation.myop_excel import HISTORY, MEETINGS
from outage_visualisation.workspace import Workspace

from .conftest import fs, workbook
from .test_api import CLIENT, local, upload
from .test_myop import change, loaded, post, start

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def saved(book) -> bytes:
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def edited(data: bytes, edit) -> bytes:
    book = load_workbook(io.BytesIO(data))
    edit(book)
    return saved(book)


def rewritten(data: bytes, parts: dict, compression=zipfile.ZIP_DEFLATED) -> bytes:
    """The same package with some parts changed (a function) or added (bytes)."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w", compression) as new:
        for name in old.namelist():
            value = old.read(name)
            new.writestr(name, parts[name](value) if name in parts else value)
        for name, value in parts.items():
            if name not in old.namelist():
                new.writestr(name, value)
    return out.getvalue()


def column(sheet, title: str) -> int:
    return [c.value for c in sheet[1]].index(title) + 1


def confirmed(tmp_path):
    """A client with one confirmed date change in an ended meeting."""
    client, workspace = loaded(tmp_path)
    plan, meeting = start(client)
    measure = next(m for m in plan["measures"] if m["type"] == "FS")
    assert post(client, meeting, [change(measure)]).status_code == 200
    assert client.post(f"/api/myop/meetings/{meeting}/end", headers=CLIENT).status_code == 200
    return client, workspace, measure["fs_id"], meeting


def refused(client, data: bytes, words: str):
    before = client.get("/api/plan").json()
    report = upload(client, "/api/imports/validate/plan", "neu.xlsx", data).json()
    assert not report["valid"], report
    assert any(words in c["detail"] for c in report["checks"]), report["checks"]
    response = upload(client, "/api/plan", "neu.xlsx", data)
    assert response.status_code == 422, response.text
    assert client.get("/api/plan").json() == before


@pytest.mark.parametrize("title", ["Measures", "Maßnahmen"])
def test_two_measure_sheets_are_refused_as_ambiguous(tmp_path, title):
    client, _ = loaded(tmp_path)

    def second(book):
        book.create_sheet(title, 0)["A1"] = "Köder"

    refused(client, edited(demo_plan(), second), "mehrere Maßnahmenblätter")


def test_myop_dates_on_anything_but_an_outage_are_refused(tmp_path):
    client, _ = loaded(tmp_path)
    stored = client.get("/api/plan.xlsx").content

    def poison(book):
        sheet = book["Massnahmen"]
        row = next(r for r in range(2, sheet.max_row + 1) if sheet.cell(r, column(sheet, "Typ")).value == "ABN")
        for name in ("MYOP Start", "MYOP End"):
            sheet.cell(row, column(sheet, f"Discussed in MYOP | {name}"), "2027-08-01T07:00:00+02:00")

    refused(client, edited(stored, poison), "nur für Freischaltungen")


def test_a_history_row_may_not_take_the_id_of_an_original_entry(tmp_path):
    client, _ = loaded(tmp_path)
    fs_id = "FS-EIGEN"
    book = load_workbook(io.BytesIO(demo_plan()))
    sheet = book["Massnahmen"]
    sheet.cell(1, sheet.max_column + 1, "FS_ID")
    sheet.cell(2, sheet.max_column, fs_id)
    history = book.create_sheet(HISTORY)
    history.append(myop_excel.HISTORY_HEADERS)
    history.append([str(uuid5(NAMESPACE_URL, f"original:{fs_id}")), fs_id, None, None, "2027-01-01",
                    "2027-01-01T10:00:00+01:00", "Fremd", "comment", None, None, None, None, "x", 0])
    client.delete("/api/plan", headers=CLIENT)
    refused(client, saved(book), "Doppelte MYOP-Historieneinträge")


def test_nothing_is_stored_that_cannot_be_read_back(tmp_path, monkeypatch):
    client, workspace = loaded(tmp_path)
    stored = (tmp_path / "plan.xlsx").read_bytes()
    monkeypatch.setattr(myop_excel, "export", lambda data, plan: b"kaputt")
    with pytest.raises(PlanError, match="zurückgelesen"):
        workspace.set_plan(demo_plan(), "neu.xlsx")
    assert (tmp_path / "plan.xlsx").read_bytes() == stored
    response = client.post("/api/myop/meetings", headers=CLIENT,
                           json={"date": "2027-03-03", "title": "T", "modified_by": "A"})
    assert response.status_code == 409
    assert (tmp_path / "plan.xlsx").read_bytes() == stored
    assert client.get("/api/plan").json()["meetings"] == []


@pytest.mark.parametrize("action", ["replace", "close"])
def test_an_unreadable_stored_plan_is_archived_before_it_goes(tmp_path, action):
    loaded(tmp_path)
    (tmp_path / "plan.xlsx").write_bytes(b"nicht lesbar, aber vielleicht wertvoll")
    workspace = Workspace(tmp_path)
    assert workspace.plan is None and workspace.problem
    workspace.set_plan(demo_plan(), "neu.xlsx") if action == "replace" else workspace.clear_plan()
    kept = [p.read_bytes() for p in (tmp_path / "history").iterdir()]
    assert b"nicht lesbar, aber vielleicht wertvoll" in kept


def test_an_unreadable_stored_plan_does_not_block_another_map(tmp_path):
    loaded(tmp_path)
    (tmp_path / "plan.xlsx").write_bytes(b"defekt")
    workspace = Workspace(tmp_path)
    workspace.set_map((tmp_path / "map.svg").read_bytes(), "netz.svg")
    assert workspace.plan is None and "Plan" in workspace.problem
    assert not (tmp_path / "plan.xlsx").exists()
    assert b"defekt" in [p.read_bytes() for p in (tmp_path / "history").iterdir()]


def test_any_error_while_restoring_is_reported_instead_of_stopping_the_start(tmp_path, monkeypatch):
    loaded(tmp_path)
    monkeypatch.setattr("outage_visualisation.workspace.read_plan", lambda *a, **k: [][0])
    workspace = Workspace(tmp_path)
    assert workspace.index is not None and workspace.plan is None and workspace.problem


def test_missing_plan_details_do_not_lose_the_plan(tmp_path):
    loaded(tmp_path)
    (tmp_path / "plan.json").write_text("{", encoding="utf-8")
    assert Workspace(tmp_path).plan is not None


def test_case_variants_of_the_record_sheets_do_not_divert_the_records(tmp_path):
    client, _ = loaded(tmp_path)

    def variants(book):
        book.create_sheet(MEETINGS.lower()).append(myop_excel.MEETING_HEADERS)
        book.create_sheet(HISTORY.lower()).append(myop_excel.HISTORY_HEADERS)

    client.delete("/api/plan", headers=CLIENT)
    assert upload(client, "/api/plan", "p.xlsx", edited(demo_plan(), variants)).status_code == 200
    start(client)
    again = Workspace(tmp_path).plan
    assert [m.title for m in again.meetings] == ["MYOP März"]
    names = load_workbook(io.BytesIO((tmp_path / "plan.xlsx").read_bytes())).sheetnames
    assert sorted(n for n in names if n.casefold() == MEETINGS.casefold()) == [MEETINGS]
    assert not any(n.endswith("1") for n in names)


def shared_string_formula(data: bytes) -> bytes:
    """A formula cell whose cached value points into the author's own string table."""
    data = edited(data, lambda book: book["Massnahmen"].__setitem__("M1", "Zusatz"))

    def sheet(value):
        root = fromstring(value)
        row = next(r for r in root.iter(f"{{{NS}}}row") if r.get("r") == "2")
        cell = ET.SubElement(row, f"{{{NS}}}c", r="M2", t="s")
        ET.SubElement(cell, f"{{{NS}}}f").text = '"a"'
        ET.SubElement(cell, f"{{{NS}}}v").text = "499"
        return ET.tostring(root)

    strings = (f'<sst xmlns="{NS}">' + "".join(f"<si><t>s{i}</t></si>" for i in range(500)) + "</sst>").encode()
    types = lambda value: value.replace(b"</Types>", b'<Override PartName="/xl/sharedStrings.xml" ContentType="'
                                        b'application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>') \
        if b"sharedStrings" not in value else value
    relations = lambda value: value.replace(
        b"</Relationships>", b'<Relationship Id="rIdStrings" Type="http://schemas.openxmlformats.org/officeDocument/'
        b'2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>') \
        if b"sharedStrings" not in value else value
    return rewritten(data, {"xl/worksheets/sheet1.xml": sheet, "xl/sharedStrings.xml": (lambda _: strings)
                            if "xl/sharedStrings.xml" in zipfile.ZipFile(io.BytesIO(data)).namelist() else strings,
                            "[Content_Types].xml": types, "xl/_rels/workbook.xml.rels": relations})


def test_a_text_formula_with_a_shared_string_result_survives_the_rewrite(tmp_path):
    client, workspace = loaded(tmp_path)
    workspace.set_plan(shared_string_formula(demo_plan()), "formel.xlsx")
    assert Workspace(tmp_path).plan is not None
    cached = load_workbook(io.BytesIO((tmp_path / "plan.xlsx").read_bytes()), data_only=True)["Massnahmen"]["M2"].value
    assert cached == "s499"


def test_only_the_usual_zip_methods_are_unpacked(tmp_path):
    client, _ = loaded(tmp_path)
    refused(client, rewritten(demo_plan(), {}, zipfile.ZIP_BZIP2), "Kompressionsverfahren")


def test_another_plan_that_only_shares_a_project_gets_nothing_of_this_one(tmp_path):
    client, workspace, fs_id, meeting = confirmed(tmp_path)
    project = workspace.plan.projects[0].id
    circuit = next(e.id for e in workspace.index.elements.values() if e.type == "SK")
    other = workbook(measures=[fs("FREMD", circuit=circuit, start=datetime(2028, 1, 1), end=datetime(2028, 1, 2))],
                     projects=[[project, "Anderes Vorhaben", None, "Approved", None, None]])
    response = upload(client, "/api/plan", "fremd.xlsx", other)
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["meetings"] == []
    assert {e["modified_by"] for e in plan["discussion_history"]} <= {"Excel-Import"}
    assert all(e["fs_id"] != fs_id for e in plan["discussion_history"])


def test_a_bare_revision_number_does_not_replace_confirmed_dates(tmp_path):
    client, _, fs_id, _ = confirmed(tmp_path)

    def forge(book):
        sheet = book["Massnahmen"]
        for row in range(2, sheet.max_row + 1):
            if sheet.cell(row, column(sheet, "FS_ID")).value == fs_id:
                sheet.cell(row, column(sheet, "Discussed in MYOP | Revision"), 99)
                sheet.cell(row, column(sheet, "Discussed in MYOP | MYOP Start"), "2029-01-01T07:00:00+01:00")
                sheet.cell(row, column(sheet, "Discussed in MYOP | MYOP End"), "2029-01-02T07:00:00+01:00")

    refused(client, edited(client.get("/api/plan.xlsx").content, forge), "Revision 99")


def history_row(book, meeting: str, **values):
    sheet = book[HISTORY]
    heads = [c.value for c in sheet[1]]
    template = next(r for r in sheet.iter_rows(min_row=2, values_only=True) if r[heads.index("Meeting ID")] == meeting)
    row = dict(zip(heads, template)) | {"Event ID": "neu-1", "Type": "comment", "Comment": "nachgetragen"} | values
    sheet.append([row[h] for h in heads])
    for table in list(sheet.tables):
        del sheet.tables[table]


def test_no_entry_is_added_to_a_meeting_that_has_ended(tmp_path):
    client, _, _, meeting = confirmed(tmp_path)
    data = edited(client.get("/api/plan.xlsx").content, lambda book: history_row(book, meeting))
    refused(client, data, "beendete Besprechung")


@pytest.mark.parametrize("values", [{"Modified By": "Jemand Anderes"}, {"Meeting Date": "2027-04-01"}])
def test_an_entry_has_to_match_its_meeting(tmp_path, values):
    client, _, _, meeting = confirmed(tmp_path)
    data = edited(client.get("/api/plan.xlsx").content, lambda book: history_row(book, meeting, **values))
    client.delete("/api/plan", headers=CLIENT)
    refused(client, data, "passt nicht zur Besprechung")


def test_the_check_lists_what_the_file_changes_in_the_agreed_state(tmp_path):
    client, workspace, fs_id, _ = confirmed(tmp_path)
    older = client.get("/api/plan.xlsx").content
    plan, meeting = start(client)
    measure = next(m for m in plan["measures"] if m["fs_id"] == fs_id)
    assert post(client, meeting, [change(measure)]).status_code == 200
    newer = client.get("/api/plan.xlsx").content
    client.delete("/api/plan", headers=CLIENT)
    assert upload(client, "/api/plan", "alt.xlsx", older).status_code == 200
    report = upload(client, "/api/imports/validate/plan", "neu.xlsx", newer).json()
    assert report["valid"], report
    notes = [i["message"] for i in report["issues"] if i["sheet"] == "MYOP-Abgleich"]
    assert any(measure["id"] in n and "MYOP-Termin" in n for n in notes), notes
    assert any("Besprechung" in n and "offen" in n for n in notes), notes
    assert any("Historieneinträge" in n for n in notes), notes


def test_the_check_names_discussed_measures_that_disappear_or_move(tmp_path):
    client, workspace, fs_id, _ = confirmed(tmp_path)
    measure = next(m for m in workspace.plan.measures if m.fs_id == fs_id)

    def drop(book):
        sheet = book["Massnahmen"]
        for row in range(sheet.max_row, 1, -1):
            if sheet.cell(row, column(sheet, "FS_ID")).value == fs_id:
                sheet.delete_rows(row)
        for table in list(sheet.tables):
            del sheet.tables[table]

    report = upload(client, "/api/imports/validate/plan", "ohne.xlsx",
                    edited(client.get("/api/plan.xlsx").content, drop)).json()
    assert any(measure.id in i["message"] and "fehlt" in i["message"] for i in report["issues"]), report


@pytest.mark.parametrize("edit, words", [
    (lambda rows: rows.append([c.value for c in rows[2]]), "Besprechungs-ID"),
    (lambda rows: (rows.append(["m-2", "2027-05-05", "A", "", "B", None]),
                   rows.append(["m-3", "2027-05-06", "C", "", "B", None])), "mehrere offene"),
])
def test_meetings_have_to_be_unambiguous(tmp_path, edit, words):
    client, _, _, _ = confirmed(tmp_path)

    def meetings(book):
        sheet = book[MEETINGS]
        for table in list(sheet.tables):
            del sheet.tables[table]
        edit(sheet)

    data = edited(client.get("/api/plan.xlsx").content, meetings)
    client.delete("/api/plan", headers=CLIENT)
    refused(client, data, words)


def test_times_without_a_zone_are_refused_and_foreign_zones_are_converted(tmp_path):
    client, _, fs_id, _ = confirmed(tmp_path)
    stored = client.get("/api/plan.xlsx").content
    client.delete("/api/plan", headers=CLIENT)

    def naive(book):
        sheet = book[HISTORY]
        sheet.cell(2, column(sheet, "Recorded At"), "2027-01-01T10:00:00")

    refused(client, edited(stored, naive), "Zeitzone")

    def utc(book):
        sheet = book["Massnahmen"]
        for row in range(2, sheet.max_row + 1):
            for name in ("MYOP Start", "MYOP End"):
                cell = sheet.cell(row, column(sheet, f"Discussed in MYOP | {name}"))
                if cell.value:
                    cell.value = datetime.fromisoformat(cell.value).astimezone(ZoneInfo("UTC")).isoformat()

    from zoneinfo import ZoneInfo
    plan = upload(client, "/api/plan", "utc.xlsx", edited(stored, utc)).json()
    measure = next(m for m in plan["measures"] if m["fs_id"] == fs_id)
    assert measure["myop_start"][-6:] in ("+01:00", "+02:00")


def test_a_stored_table_has_no_second_filter_on_its_sheet(tmp_path):
    client, _ = loaded(tmp_path)
    book = load_workbook(io.BytesIO(client.get("/api/plan.xlsx").content))
    for sheet in book:
        if sheet.tables:
            assert sheet.auto_filter.ref is None, sheet.title


def test_only_real_query_table_parts_are_carried_over(tmp_path):
    client, _ = loaded(tmp_path)
    data = rewritten(demo_plan(), {"xl/queryTables/../../fremd.bin": b"x", "xl/queryTables/notiz.txt": b"x"})
    assert upload(client, "/api/plan", "p.xlsx", data).status_code == 200
    with zipfile.ZipFile(io.BytesIO(client.get("/api/plan.xlsx").content)) as archive:
        assert not [n for n in archive.namelist() if "fremd" in n or "notiz" in n]


def test_a_direct_plan_upload_wants_a_workbook_name(tmp_path):
    client, _ = loaded(tmp_path)
    assert upload(client, "/api/plan", "plan.exe", demo_plan()).status_code == 422


def test_loading_the_example_keeps_a_copy_of_what_was_there(tmp_path):
    client, _, _, _ = confirmed(tmp_path)
    before = (tmp_path / "plan.xlsx").read_bytes()
    assert client.post("/api/demo", headers=CLIENT).status_code == 200
    assert before in [p.read_bytes() for p in (tmp_path / "history").iterdir()]


def test_equipment_addresses_that_differ_only_in_case_are_not_guessed(index):
    from outage_visualisation.excel import _Resolver
    from outage_visualisation.svg_map import load_map
    svg = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9" data-schema="gridplanner-svg/1">'
           b'<g id="ab" data-type="UA" data-code="eins"><circle r="1"/></g>'
           b'<g id="AB" data-type="UA" data-code="zwei"><circle r="1"/></g>'
           b'<g id="x" data-type="UA" data-code="ab2" data-uuid="y"><circle r="1"/></g>'
           b'<g id="y" data-type="UA" data-code="drei"><circle r="1"/></g></svg>')
    resolver = _Resolver(load_map(svg)[1])
    assert resolver.find("ab") == "ab" and resolver.find("AB") == "AB"
    assert resolver.find("Ab") is None  # could mean either
    assert resolver.find("y") == "y"  # an id wins over another element's UUID
    assert resolver.find("EINS") == "ab"


def test_the_direct_routes_refuse_what_the_check_refuses(tmp_path):
    client, _ = loaded(tmp_path)
    before = client.get("/api/plan").json()
    unknown = workbook(measures=[fs("FS-UNBEKANNT", circuit="GIBT-ES-NICHT")])
    assert upload(client, "/api/plan", "fehler.xlsx", unknown).status_code == 422
    assert upload(client, "/api/plan", "leer.xlsx", workbook()).status_code == 422
    other_map = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9" data-schema="gridplanner-svg/1">'
                 b'<g id="A" data-type="UA" data-code="A"><circle r="1"/></g></svg>')
    assert upload(client, "/api/map", "fremd.svg", other_map).status_code == 422
    assert client.get("/api/plan").json() == before
    assert client.get("/api/map").json()["title"].startswith("Beispielnetz")


def test_the_interface_learns_why_stored_data_is_missing_without_the_home_folder_name(tmp_path, monkeypatch):
    loaded(tmp_path)
    (tmp_path / "plan.xlsx").write_bytes(b"defekt")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path.parent))
    meta = local(tmp_path).get("/api/meta").json()
    assert "Plan" in meta["problem"]
    assert meta["workspace"] == "~" + os.sep + tmp_path.name


def test_every_view_request_names_its_client(tmp_path):
    client, _ = loaded(tmp_path)
    assert client.post("/api/scene", json={}).status_code == 403
    assert client.post("/api/scene", json={}, headers=CLIENT).status_code == 200
