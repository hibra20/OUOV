import io
from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from outage_visualisation.demo import demo_plan_items
from outage_visualisation.excel import PlanError, read_plan, write_workbook

from .conftest import MEASURE_HEADER, fs, workbook


def read(index, *args, **kwargs):
    return read_plan(workbook(*args, **kwargs), "plan.xlsx", index)


def test_the_example_workbook_is_read_back_completely(plan):
    measures, projects = demo_plan_items()
    assert plan.issues == []
    assert {m.id: [t.element_id for t in m.targets] for m in plan.measures} == \
           {m.id: [t.element_id for t in m.targets] for m in measures}
    assert {m.id: (m.start, m.end, m.status) for m in plan.measures} == \
           {m.id: (m.start, m.end, m.status) for m in measures}
    assert {p.id: p.element_ids for p in plan.projects} == {p.id: p.element_ids for p in projects}


def test_equipment_is_addressed_by_circuit_leg_branch_or_code(index):
    result = read(index, [
        fs("A", circuit="SK-380-DEMO0003"),
        fs("B", circuit="SK-380-DEMO0003", equipment="SK-380-DEMO0003_B1"),
        fs("C", equipment="sk-380-demo0003/4"),
        fs("D", equipment="TR-DEMO0001"),
    ])
    assert result.issues == []
    assert {m.id: m.targets[0].element_id for m in result.measures} == {
        "A": "SK-380-DEMO0003", "B": "SK-380-DEMO0003_B1", "C": "SK-380-DEMO0003_4", "D": "TR-DEMO0001"}


def test_rows_with_errors_are_reported_with_their_position_and_left_out(index):
    result = read(index, [
        fs("OK", circuit="SK-380-DEMO0001"),
        fs("UNKNOWN", circuit="SK-380-NIX"),
        fs("FOREIGN", circuit="SK-380-DEMO0001", equipment="SK-380-DEMO0003_B1"),
        fs("NOTHING"),
        fs("BACKWARDS", circuit="SK-380-DEMO0001", end=datetime(2027, 1, 1)),
        fs("NOEND", circuit="SK-380-DEMO0001", end=None),
        fs("TYPE", circuit="SK-380-DEMO0001", kind="XX"),
        fs("STATE", circuit="SK-380-DEMO0001", status="Vielleicht"),
        fs("DATE", circuit="SK-380-DEMO0001", start="bald"),
        fs("NOTACIRCUIT", circuit="UA-DEMO0001"),
    ])
    assert [m.id for m in result.measures] == ["OK"]
    assert [(i.row, i.severity) for i in result.issues] == [(r, "error") for r in range(3, 12)]
    assert result.issues[0].column == "Stromkreis_ID"


def test_several_rows_with_one_id_form_one_measure(index):
    result = read(index, [fs("M", circuit="SK-380-DEMO0001"), fs("M", circuit="SK-380-DEMO0002"),
                          fs("M", circuit="SK-380-DEMO0002"), fs("M", equipment="TR-DEMO0001", kind="ABN")])
    assert len(result.measures) == 1 and len(result.measures[0].targets) == 2
    assert [i.severity for i in result.issues] == ["warning", "error"]


def test_dates_without_time_cover_whole_days_in_berlin_time(index):
    result = read(index, [fs("TEXT", circuit="SK-380-DEMO0001", start="01.03.2027", end="2027-03-02"),
                          fs("CELL", circuit="SK-380-DEMO0002", start=date(2027, 7, 1), end=date(2027, 7, 1)),
                          fs("POINT", circuit="SK-380-DEMO0001", kind="IBN", end=None)])
    by_id = {m.id: m for m in result.measures}
    assert by_id["TEXT"].start.isoformat() == "2027-03-01T00:00:00+01:00"
    assert by_id["TEXT"].end.isoformat() == "2027-03-02T23:59:59+01:00"
    assert by_id["CELL"].end.isoformat() == "2027-07-01T23:59:59+02:00"
    assert by_id["POINT"].end is None


def test_german_states_and_english_headers_are_accepted(index):
    header = ["Measure_ID", "Measure_Type", "Circuit_ID", "Equipment", "Start_Date", "End_Date", "Status"]
    result = read(index, [fs("A", circuit="SK-380-DEMO0001", kind="Freischaltung", status="Bestätigt")],
                  header=header)
    assert result.issues == [] and result.measures[0].status == "Confirmed" and result.measures[0].type == "FS"


def test_projects_without_measures_and_unknown_project_references(index):
    result = read(index, projects=[["P1", "Eins", "rot", None, None, None]],
                  links=[["P1", None, "UA-DEMO0001"], ["P2", None, "UA-DEMO0001"]])
    assert [(p.id, p.element_ids, p.status) for p in result.projects] == [("P1", ["UA-DEMO0001"], "In Planning")]
    assert [i.severity for i in result.issues] == ["warning", "error"]


def test_missing_columns_and_foreign_files(index):
    result = read(index, [["A"]], header=["Massnahme_ID"])
    assert "Pflichtspalte" in result.issues[0].message
    with pytest.raises(PlanError, match="keine lesbare"):
        read_plan(b"text", "x.xlsx", index)


def test_the_template_offers_the_equipment_of_the_map(index):
    book = load_workbook(io.BytesIO(write_workbook(index)))
    assert book.sheetnames == ["Massnahmen", "Projekte", "Projekt_Equipment", "Betriebsmittel", "Anleitung"]
    assert [c.value for c in book["Massnahmen"][1]] == MEASURE_HEADER
    listed = [row[0].value for row in book["Betriebsmittel"].iter_rows(min_row=2)]
    assert set(listed) == set(index.elements)
    circuits = sum(1 for e in index.elements.values() if e.type == "SK")
    assert all(index.elements[i].type == "SK" for i in listed[:circuits])
    assert len(book["Massnahmen"].data_validations.dataValidation) == 4


def test_names_that_look_like_formulas_stay_text(index):
    changed = index.model_copy(deep=True)
    changed.elements["UA-DEMO0001"].name = '=HYPERLINK("http://example.org")'
    book = load_workbook(io.BytesIO(write_workbook(changed)))
    cells = [c for row in book["Betriebsmittel"].iter_rows() for c in row if str(c.value).startswith("=")]
    assert cells and all(c.data_type == "s" for c in cells)


def test_equipment_that_cannot_be_highlighted_is_named_with_its_measure(index):
    changed = index.model_copy(deep=True)
    changed.elements["UA-DEMO0006"].drawn = False
    result = read(changed, [fs("FS-A", circuit="SK-380-NIX"), fs("FS-B", equipment="TR-NIX"),
                            fs("FS-C", circuit="SK-380-DEMO0001", equipment="TR-DEMO0001"),
                            fs("FS-D", equipment="UA-DEMO0006")],
                  projects=[["P1", "Eins"]], links=[["P1", None, "UA-NIX"]])
    assert result.measures == []
    assert {(i.entry, i.kind, i.reference) for i in result.issues} == {
        ("FS-A", "missing", "SK-380-NIX"), ("FS-B", "missing", "TR-NIX"), ("FS-C", "mismatch", "TR-DEMO0001"),
        ("FS-D", "undrawn", "UA-DEMO0006"), ("P1", "missing", "UA-NIX")}
    assert all(i.severity == "error" and i.row for i in result.issues)


def test_every_group_of_a_map_knows_whether_it_has_a_symbol(index):
    assert all(e.drawn for e in index.elements.values())
