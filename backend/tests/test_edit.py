"""The loaded plan as one table that can be edited: reported dates stay, discussed ones are
two columns beside them, and nothing is taken over that would not pass the import check."""

from datetime import datetime

import pytest
from openpyxl import load_workbook

from outage_visualisation.demo import drawing
from outage_visualisation import myop_excel, plan_edit
from outage_visualisation.workspace import Workspace

from .conftest import MEASURE_HEADER, fs, workbook
from .test_api import CLIENT, local, upload
from .test_myop import loaded

CIRCUIT, OTHER = "SK-380-DEMO0001", "SK-380-DEMO0002"


def planned(tmp_path, measures=None, **sheets):
    client = local(tmp_path)
    assert upload(client, "/api/map", "netz.svg", drawing()).status_code == 200  # ids that read as codes
    rows = measures if measures is not None else [
        fs("FS-1", circuit=CIRCUIT) + [None, None, None, "Team", "erste"],
        fs("ABN-1", circuit=OTHER, kind="ABN", end=None),
    ]
    response = upload(client, "/api/plan", "p.xlsx", workbook(rows, **sheets))
    assert response.status_code == 200, response.text
    return client


def table(client):
    answer = client.get("/api/plan/editor")
    assert answer.status_code == 200, answer.text
    return answer.json()


def sheet(view, name="Massnahmen"):
    return next(s for s in view["sheets"] if s["name"] == name)


def column(view, title, name="Massnahmen"):
    return [c["title"] for c in sheet(view, name)["columns"]].index(title)


def key(view, title, name="Massnahmen"):
    return sheet(view, name)["columns"][column(view, title, name)]["key"]


def row(view, number, name="Massnahmen"):
    return next(r for r in sheet(view, name)["rows"] if r[0] == number)


def value(view, number, title, name="Massnahmen"):
    return row(view, number, name)[1][column(view, title, name)]


def save(client, view, cells=(), added=(), deleted=(), by="Kim", comment=""):
    body = {"version": view["version"], "modified_by": by, "comment": comment,
            "cells": [{"sheet": "Massnahmen", "row": r, "key": key(view, title), "value": v} for r, title, v in cells],
            "added": [{"sheet": "Massnahmen", "values": {key(view, t): v for t, v in values.items()}} for values in added],
            "deleted": [{"sheet": "Massnahmen", "row": r} for r in deleted]}
    return client.post("/api/plan/edit", json=body, headers=CLIENT)


def saved(client, view, **changes):
    response = save(client, view, **changes)
    assert response.status_code == 200 and response.json()["saved"], response.text
    return response.json()


def refused(client, view, **changes):
    response = save(client, view, **changes)
    assert response.status_code == 200 and not response.json()["saved"], response.text
    return response.json()


def measure(client, identifier):
    return next(m for m in client.get("/api/plan").json()["measures"] if m["id"] == identifier)


def test_the_table_is_one_with_the_discussed_dates_beside_the_reported_ones(tmp_path):
    view = table(planned(tmp_path))
    assert [s["name"] for s in view["sheets"]] == ["Massnahmen"]  # no sheets of records, no empty ones
    titles = [c["title"] for c in sheet(view)["columns"]]
    end = titles.index("Ende")
    assert titles[end + 1:end + 3] == ["Besprochen Beginn", "Besprochen Ende"]
    assert not any("MYOP" in t or t == "FS_ID" for t in titles)
    assert value(view, 2, "Beginn") == "01.03.2027 07:00" and value(view, 2, "Besprochen Beginn") == ""
    locks = row(view, 2)[2]
    assert "Besprochen" in locks[str(column(view, "Beginn"))]  # a reported date stays
    assert str(column(view, "Besprochen Beginn")) not in locks
    abn = row(view, 3)[2]
    assert str(column(view, "Beginn")) not in abn
    assert "Freischaltungen" in abn[str(column(view, "Besprochen Beginn"))]


def test_a_plan_with_projects_shows_them_without_the_record_sheets(tmp_path):
    client = local(tmp_path)
    client.post("/api/demo", headers=CLIENT)
    names = [s["name"] for s in table(client)["sheets"]]
    assert names == ["Massnahmen", "Projekte", "Projekt_Equipment"]


def test_without_a_plan_there_is_no_table(tmp_path):
    assert local(tmp_path).get("/api/plan/editor").status_code == 404


def test_a_discussed_date_is_recorded_and_the_reported_one_stays(tmp_path):
    client = planned(tmp_path)
    view = table(client)
    saved(client, view, cells=[(2, "Besprochen Beginn", "08.03.2027 07:00"),
                               (2, "Besprochen Ende", "12.03.2027 18:00")], comment="verschoben")
    changed = measure(client, "FS-1")
    assert changed["start"].startswith("2027-03-01T07:00") and changed["myop_start"].startswith("2027-03-08T07:00")
    assert changed["revision"] == 1
    entry = client.get("/api/plan").json()["discussion_history"][-1]
    assert (entry["kind"], entry["modified_by"], entry["comment"]) == ("confirmed", "Kim", "verschoben")
    after = table(client)
    assert value(after, 2, "Besprochen Ende") == "12.03.2027 18:00" and value(after, 2, "Beginn") == "01.03.2027 07:00"
    # kept across a restart, and the export still passes the import check
    assert next(m for m in Workspace(tmp_path).plan.measures if m.id == "FS-1").revision == 1
    exported = client.get("/api/plan.xlsx").content
    report = upload(client, "/api/imports/validate/plan", "p.xlsx", exported).json()
    assert report["valid"], report["issues"]


def test_clearing_the_discussed_dates_returns_to_the_reported_ones(tmp_path):
    client = planned(tmp_path)
    saved(client, table(client), cells=[(2, "Besprochen Beginn", "08.03.2027"), (2, "Besprochen Ende", "12.03.2027")])
    saved(client, table(client), cells=[(2, "Besprochen Beginn", ""), (2, "Besprochen Ende", "")])
    changed = measure(client, "FS-1")
    assert changed["revision"] == 2 and changed["myop_start"] == changed["start"] and changed["myop_end"] == changed["end"]


def test_a_discussed_date_needs_a_name_unless_a_meeting_is_running(tmp_path):
    client = planned(tmp_path)
    answer = refused(client, table(client), cells=[(2, "Besprochen Beginn", "02.03.2027 07:00")], by="  ")
    assert "Bearbeiter" in answer["message"]
    client.post("/api/myop/meetings", headers=CLIENT, json={"date": "2027-01-05", "title": "T", "modified_by": "Alex"})
    saved(client, table(client), cells=[(2, "Besprochen Beginn", "02.03.2027 07:00")], by="")
    plan = client.get("/api/plan").json()
    assert plan["discussion_history"][-1]["modified_by"] == "Alex"
    assert plan["discussion_history"][-1]["meeting_id"] == plan["meetings"][-1]["id"]


def test_other_cells_are_changed_and_the_previous_file_is_kept(tmp_path):
    client = planned(tmp_path)
    before = len(list((tmp_path / "history").rglob("*.xlsx")))
    view = table(client)
    saved(client, view, cells=[(2, "Verantwortlich", "Neu"), (2, "Stromkreis_ID", OTHER), (3, "Beginn", "05.04.2027")])
    assert measure(client, "FS-1")["responsible"] == "Neu"
    assert measure(client, "FS-1")["targets"][0]["element_id"] == OTHER
    assert measure(client, "ABN-1")["start"].startswith("2027-04-05")
    history = client.get("/api/plan").json()["discussion_history"]
    assert any(e["kind"] == "comment" and "Tabelle" in e["comment"] for e in history)  # a moved ABN is noted
    assert len(list((tmp_path / "history").rglob("*.xlsx"))) > before


def test_a_wrong_entry_is_explained_and_nothing_is_changed(tmp_path):
    client = planned(tmp_path)
    view = table(client)
    answer = refused(client, view, cells=[(2, "Stromkreis_ID", "SK-380-DEMO001")])
    issue = next(i for i in answer["issues"] if i["severity"] == "error")
    assert (issue["row"], issue["column"]) == (2, "Stromkreis_ID") and "Ähnliche" in issue["fix"]
    answer = refused(client, view, cells=[(2, "Besprochen Ende", "bald")])
    issue = next(i for i in answer["issues"] if i["severity"] == "error")
    assert (issue["row"], issue["column"]) == (2, "Besprochen Ende")
    answer = refused(client, view, cells=[(2, "Besprochen Ende", "01.01.2020")])
    assert "vor dem Beginn" in answer["message"]
    assert measure(client, "FS-1")["targets"][0]["element_id"] == CIRCUIT and measure(client, "FS-1")["revision"] == 0
    assert table(client)["version"] == view["version"]


def test_locked_cells_cannot_be_overwritten_by_hand(tmp_path):
    client = planned(tmp_path)
    answer = refused(client, table(client), cells=[(2, "Beginn", "02.03.2027")])
    assert "Besprochen" in answer["message"]


def test_rows_are_added_and_deleted(tmp_path):
    client = planned(tmp_path)
    answer = saved(client, table(client), deleted=[3], added=[
        {"Massnahme_ID": "FS-2", "Typ": "FS", "Stromkreis_ID": OTHER, "Beginn": "01.05.2027 07:00",
         "Ende": "02.05.2027 18:00", "Status": "Draft"}])
    assert answer["added_rows"] == [4]
    assert sorted(m["id"] for m in client.get("/api/plan").json()["measures"]) == ["FS-1", "FS-2"]
    assert measure(client, "FS-2")["fs_id"] != measure(client, "FS-1")["fs_id"]


def test_a_new_row_that_is_incomplete_is_reported_with_its_number(tmp_path):
    client = planned(tmp_path)
    answer = refused(client, table(client), added=[{"Massnahme_ID": "FS-9", "Typ": "FS", "Stromkreis_ID": OTHER}])
    assert answer["added_rows"] == [4]
    assert any(i["row"] == 4 and i["column"] == "Beginn" for i in answer["issues"])


def test_a_measure_of_several_rows_stays_one(tmp_path):
    rows = [fs("FS-1", circuit=CIRCUIT), fs("FS-1", circuit=OTHER)]
    client = planned(tmp_path, rows)
    saved(client, table(client), cells=[(3, "Status", "Completed")])
    one = [m for m in client.get("/api/plan").json()["measures"]]
    assert len(one) == 1 and one[0]["status"] == "Completed" and len(one[0]["targets"]) == 2
    saved(client, table(client), cells=[(2, "Besprochen Beginn", "02.03.2027 07:00")])
    after = table(client)
    assert value(after, 3, "Besprochen Beginn") == "02.03.2027 07:00"


def test_a_discussed_measure_keeps_its_identifier(tmp_path):
    client = planned(tmp_path)
    saved(client, table(client), cells=[(2, "Besprochen Beginn", "02.03.2027 07:00")])
    locks = row(table(client), 2)[2]
    assert str(column(table(client), "Massnahme_ID")) in locks and str(column(table(client), "Typ")) in locks


def test_an_outdated_table_is_not_saved(tmp_path):
    client = planned(tmp_path)
    view = table(client)
    saved(client, view, cells=[(2, "Grund", "x")])
    response = save(client, view, cells=[(2, "Grund", "y")])
    assert response.status_code == 409 and "inzwischen" in response.json()["detail"]


def test_typed_text_never_becomes_a_formula_and_formulas_are_not_overwritten(tmp_path):
    data = workbook([fs("FS-1", circuit=CIRCUIT) + [None, None, '="a"&"b"', None, None]])
    client = local(tmp_path)
    client.post("/api/demo", headers=CLIENT)
    client.delete("/api/plan", headers=CLIENT)
    assert upload(client, "/api/plan", "p.xlsx", data).status_code == 200
    answer = refused(client, table(client), cells=[(2, "Grund", "neu")])
    assert "Formel" in answer["message"]
    saved(client, table(client), cells=[(2, "Verantwortlich", "=1+1")])
    import io
    book = load_workbook(io.BytesIO(client.get("/api/plan.xlsx").content))
    cell = book["Massnahmen"].cell(2, MEASURE_HEADER.index("Verantwortlich") + 1)
    assert cell.value == "=1+1" and cell.data_type == "s"
    assert book["Massnahmen"].cell(2, MEASURE_HEADER.index("Grund") + 1).data_type == "f"


def test_editing_needs_the_client_header(tmp_path):
    assert planned(tmp_path).post("/api/plan/edit", json={}).status_code == 403


def test_only_discussed_dates_leave_the_reported_rows_unread(tmp_path, monkeypatch):
    """Nothing in the reported rows changes then: they are not rewritten and checked a second time."""
    client = planned(tmp_path)
    view = table(client)

    def forbidden(*_):
        raise AssertionError("the reported rows were rewritten")
    monkeypatch.setattr(plan_edit, "_changed_workbook", forbidden)
    saved(client, view, cells=[(2, "Besprochen Beginn", "05.03.2027 07:00"), (2, "Besprochen Ende", "09.03.2027 18:00")])
    assert value(table(client), 2, "Besprochen Beginn") == "05.03.2027 07:00"
    assert value(table(client), 2, "Beginn") == value(view, 2, "Beginn")
    assert next(m for m in Workspace(tmp_path).plan.measures if m.id == "FS-1").myop_start is not None  # read again


def test_record_sheets_keep_their_look(tmp_path):
    client = planned(tmp_path)
    saved(client, table(client), cells=[(2, "Besprochen Beginn", "05.03.2027 07:00")])
    book = load_workbook(tmp_path / "plan.xlsx")
    history = book["MYOP Discussion History"]
    assert all(c.font.b and c.font.name == "Arial" for c in history[1])
    assert all((c.font.name, c.font.sz, c.font.b) == ("Arial", 11, False) for r in history.iter_rows(min_row=2) for c in r)
    titles = [c.value for c in history[1]]
    assert history.cell(2, titles.index("Meeting Date") + 1).number_format == "DD.MM.YYYY"


def test_a_workbook_without_formulas_is_not_packed_again():
    data = workbook([fs("FS-1")])
    assert myop_excel._keep_formula_values(data, data) is data


@pytest.mark.parametrize("sheet_xml, found", [
    (b'<c r="A1"><f>1+1</f><v>2</v></c>', True), (b'<c r="A1"><f t="shared" si="0"/></c>', True),
    (b'<x:c r="A1"><x:f>B1</x:f></x:c>', True), (b'<c r="A1" t="s"><v>0</v></c><font/><filter>', False),
    ('<c><f>1</f></c>'.encode("utf-16"), True),
])
def test_formulas_are_noticed_however_the_sheet_is_written(sheet_xml, found):
    assert myop_excel._may_hold_formulas(sheet_xml) is found
