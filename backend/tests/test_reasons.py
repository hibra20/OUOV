"""A refused file has to say why: where, what was found, what is expected, and how to fix it."""

from datetime import datetime
from pathlib import Path

import pytest

from outage_visualisation import import_validation
from outage_visualisation.demo import demo_map, demo_plan
from outage_visualisation.myop_excel import HISTORY, MEETINGS
from outage_visualisation.svg_map import load_map

from .conftest import MEASURE_HEADER, fs, workbook
from .test_api import CLIENT, local, upload
from .test_hostile_plan import column, edited
from .test_myop import loaded

ROOT = Path(__file__).resolve().parents[2]
HEAD = ('<svg xmlns="http://www.w3.org/2000/svg" data-schema="gridplanner-svg/1" '
        'viewBox="0 0 100 100">\n')


def station(extra="", code="UA-1", identifier="UA-1"):
    return (f'<g id="{identifier}" data-type="UA" data-code="{code}" data-name="A"{extra}>\n'
            f'<g id="SS-{identifier}" data-type="SS" data-code="SS-{code}" data-voltage="380">'
            '<line x1="0" y1="10" x2="20" y2="10" stroke="#D62027"/></g></g>\n')


def svg(*parts, head=HEAD) -> bytes:
    return (head + "".join(parts) + "</svg>").encode()


def check(client, kind, name, data):
    response = upload(client, f"/api/imports/validate/{kind}", name, data)
    assert response.status_code == 200, response.text
    report = response.json()
    if not report["valid"]:
        errors = [i for i in report["issues"] if i["severity"] == "error"]
        assert errors and report["errors"] == len(errors), report  # every refusal is explained
    return report


def errors(report):
    return [i for i in report["issues"] if i["severity"] == "error"]


def warnings(report):
    return [i for i in report["issues"] if i["severity"] == "warning"]


def one(issues, words):
    found = [i for i in issues if words in i["message"]]
    assert found, (words, [i["message"] for i in issues])
    return found[0]


# ------------------------------------------------------------------ maps

def test_broken_xml_names_line_column_and_the_text_there(tmp_path):
    broken = svg('<g id="a">\n', '<path d="M0 0"></g>\n')
    issue = one(errors(check(local(tmp_path), "map", "k.svg", broken)), "kein lesbares SVG")
    assert issue["line"] == 3 and "Spalte" in issue["message"]
    assert '<path d="M0 0"></g>' in issue["found"] and issue["fix"]


@pytest.mark.parametrize("data,words", [
    (b"", "leer"),
    (b"\x89PNG\r\n\x1a\n....", "PNG"),
    (b"\x1f\x8b\x08\x00....", "SVGZ"),
    (b'<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg">&a;</svg>', "ENTITY"),
    (b'<html><body/></html>', "<html>"),
])
def test_files_that_are_no_map_say_what_they_are(tmp_path, data, words):
    report = check(local(tmp_path), "map", "k.svg", data)
    issue = errors(report)[0]
    assert words in issue["message"] + (issue["found"] or ""), issue


def test_all_problems_of_a_map_are_listed_at_once_with_their_lines(tmp_path):
    broken = svg(station(), station(), station(' data-parent="NIX"', code="UA-9", identifier="UA-9"),
                 head='<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">\n')
    report = check(local(tmp_path), "map", "k.svg", broken)
    found = errors(report)
    assert one(found, "data-schema")["expected"] == "gridplanner-svg/1"
    assert "viewBox" in one(found, "viewBox")["message"]
    twice = one(found, "mehrfach")
    assert twice["reference"] == "UA-1" and twice["line"] == 4 and "Zeile 2" in twice["found"]
    unknown = one(found, "unbekannte ID")
    assert unknown["line"] == 6 and unknown["reference"] == "UA-9" and "NIX" in unknown["message"]
    assert report["errors"] >= 4


def test_a_drawing_without_equipment_says_what_its_groups_lack(tmp_path):
    drawing = svg('<g id="werk" data-type="UA"><line x1="0" y1="0" x2="1" y2="1"/></g>\n',
                  '<g id="frei"><line x1="0" y1="0" x2="1" y2="1"/></g>\n')
    report = check(local(tmp_path), "map", "k.svg", drawing)
    summary = one(errors(report), "keine Betriebsmittel")
    assert "2 Gruppen" in summary["found"] and "data-code" in summary["expected"]
    incomplete = one(warnings(report), "data-code")
    assert incomplete["reference"] == "werk" and incomplete["line"] == 2 and incomplete["fix"]


def section(identifier, **data):
    extra = "".join(f' data-{k}="{v}"' for k, v in data.items())
    return (f'<g id="{identifier}" data-type="SKZ" data-code="{identifier}"{extra}>'
            '<path d="M0 0 L5 5" stroke="#D62027"/></g>\n')


def circuit(*sections, extra=' data-voltage="380"'):
    return f'<g id="SK-1" data-type="SK" data-code="C1"{extra}>\n' + "".join(sections) + "</g>\n"


def test_connections_that_lead_nowhere_are_reported(tmp_path):
    # SS-UA-1 is the id of a busbar, its code is SS-UA-1 as well; "UA-1" is a station, "X" nothing
    drawing = svg(station(), circuit(section("Z1", circuit="SK-1", **{"from": "UA-1", "to": "X"}),
                                     section("Z2", circuit="C1")))
    report = check(local(tmp_path), "map", "k.svg", drawing)
    assert report["valid"]  # the map can be used, but the network is incomplete
    wrong = one(warnings(report), "Sammelschiene")
    assert wrong["reference"] == "Z1" and "UA-1" in wrong["found"] and "SS-UA-1" in wrong["fix"]
    assert "X" in one(warnings(report), "unbekannt")["found"]
    assert "SK-1" in one(warnings(report), "data-circuit")["fix"]  # the code was given instead of the id
    one(warnings(report), "ohne data-from")


def test_what_is_removed_from_a_drawing_is_reported(tmp_path):
    drawing = svg(station(), '<use href="#a"/>\n', '<image href="x.png"/>\n',
                  '<rect style="fill:red" width="1" height="1"/>\n')
    found = warnings(check(local(tmp_path), "map", "k.svg", drawing))
    assert one(found, "<use>")["line"] == 4 and one(found, "<image>")
    assert "style" in one(found, "style")["message"]


@pytest.mark.parametrize("path", ["docs/figma-netzkarte.svg", "docs/karten-vorlage.svg", "beispiele/beispielnetz.svg"])
def test_the_example_maps_have_nothing_to_report(tmp_path, path):
    report = check(local(tmp_path), "map", "k.svg", (ROOT / path).read_bytes())
    assert report["valid"] and report["issues"] == [], report["issues"]


def test_the_demo_map_has_nothing_to_report(tmp_path):
    assert check(local(tmp_path), "map", "k.svg", demo_map())["issues"] == []


def test_a_map_that_does_not_fit_the_loaded_plan_says_which_rows_miss_what(tmp_path):
    client = local(tmp_path)
    client.post("/api/demo", headers=CLIENT)
    smaller = demo_map().replace(b'data-code="SK-380-DEMO0001"', b'data-code="SK-380-OTHER"') \
        .replace(b'id="SK-380-DEMO0001"', b'id="SK-380-OTHER"') \
        .replace(b'data-circuit="SK-380-DEMO0001"', b'data-circuit="SK-380-OTHER"')
    report = check(client, "map", "k.svg", smaller)
    assert not report["valid"]
    missing = one(errors(report), "SK-380-DEMO0001")
    assert missing["sheet"].startswith("Geladener Plan") and missing["row"]
    assert "Plan schließen" in missing["fix"]


# ------------------------------------------------------------------ workbooks

def plan_client(tmp_path):
    client = local(tmp_path)
    assert upload(client, "/api/map", "netz.svg", demo_map()).status_code == 200
    return client


def check_plan(tmp_path, data):
    return check(plan_client(tmp_path), "plan", "p.xlsx", data)


@pytest.mark.parametrize("data,words", [
    (b"", "leer"),
    (b"Massnahme_ID;Typ\nA;FS\n", "CSV"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1....", "Kennwort"),
    (b"<html><table></table></html>", "HTML"),
    (b"PK\x03\x04 kaputt", "beschädigt"),
])
def test_a_file_that_is_no_workbook_says_why(tmp_path, data, words):
    issue = errors(check_plan(tmp_path, data))[0]
    assert "keine lesbare Excel-Arbeitsmappe" in issue["message"] and words in issue["message"], issue
    assert issue["fix"]


def other_book(rows, title="Tabelle1") -> bytes:
    import io

    from openpyxl import Workbook

    book = Workbook()
    book.active.title = title
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_a_missing_sheet_names_the_sheets_that_are_there(tmp_path):
    issue = errors(check_plan(tmp_path, other_book([["a"]])))[0]
    assert "Massnahmen" in issue["expected"] and "Tabelle1" in issue["found"] and issue["fix"]


def test_headers_in_another_row_are_pointed_out(tmp_path):
    data = other_book([["Export vom 1.1."], [], MEASURE_HEADER, fs("A", circuit="SK-380-DEMO0001")], "Massnahmen")
    issue = one(errors(check_plan(tmp_path, data)), "Pflichtspalte")
    assert "Zeile 3" in issue["fix"] and "Export vom 1.1." in issue["found"] and issue["row"] == 1


def test_cell_errors_name_the_cell_its_content_and_what_belongs_there(tmp_path):
    data = workbook([fs("A", circuit="SK-380-DEMO0001", start="bald"),
                     fs("B", circuit="SK-380-DEMO0001", kind="XX"),
                     fs("C", circuit="SK-380-DEMO0001", status="Vielleicht"),
                     fs("D", circuit="SK-380-DEMO0001", start=45500),
                     fs("E", circuit="sk 380 demo-0001"),
                     fs("F", circuit="Nordhafen – Weidenfeld 1"),
                     fs("G", circuit="SK-380-DEMO0001", end=datetime(2027, 1, 1))])
    by_row = {i["row"]: i for i in errors(check_plan(tmp_path, data))}
    assert by_row[2]["cell"] == "E2" and by_row[2]["found"] == "bald" and "01.03.2027" in by_row[2]["expected"]
    assert by_row[3]["cell"] == "B3" and by_row[3]["found"] == "XX" and "ABN" in by_row[3]["expected"]
    assert by_row[4]["cell"] == "G4" and "Confirmed" in by_row[4]["expected"]
    assert by_row[5]["found"] == "45500" and "Datum formatieren" in by_row[5]["fix"]
    assert by_row[6]["cell"] == "C6" and "SK-380-DEMO0001" in by_row[6]["fix"]
    assert "SK-380-DEMO0001" in by_row[7]["fix"] and "Name" in by_row[7]["fix"]
    assert by_row[8]["cell"] == "F8" and "01.03.2027" in by_row[8]["found"] and "01.01.2027" in by_row[8]["found"]


def broken_records(tmp_path, sheet, title, value):
    client, workspace = loaded(tmp_path)
    client.post("/api/myop/meetings", headers=CLIENT, json={"date": "2027-02-01", "title": "T", "modified_by": "x"})
    data = client.get("/api/plan.xlsx").content

    def spoil(book):
        book[sheet].cell(2, column(book[sheet], title)).value = value

    return check(client, "plan", "neu.xlsx", edited(data, spoil))


@pytest.mark.parametrize("sheet,title,value", [
    (MEETINGS, "Meeting Date", "irgendwann"),
    (HISTORY, "Revision", "drei"),
    (HISTORY, "Recorded At", "2027-01-01T10:00:00"),
])
def test_broken_meeting_records_name_sheet_cell_and_content(tmp_path, sheet, title, value):
    issue = errors(broken_records(tmp_path, sheet, title, value))[0]
    assert (issue["sheet"], issue["row"], issue["column"]) == (sheet, 2, title), issue
    assert issue["cell"] and value in issue["found"] and issue["expected"]


def test_a_broken_agreed_date_names_its_cell(tmp_path):
    client, workspace = loaded(tmp_path)
    data = client.get("/api/plan.xlsx").content

    def spoil(book):
        sheet = book["Massnahmen"]
        sheet.cell(2, column(sheet, "Discussed in MYOP | MYOP Start")).value = "morgen"

    issue = errors(check(client, "plan", "neu.xlsx", edited(data, spoil)))[0]
    assert issue["row"] == 2 and issue["column"].endswith("MYOP Start") and issue["found"] == "morgen"


def test_an_unexpected_fault_is_reported_instead_of_failing_silently(tmp_path, monkeypatch):
    client = plan_client(tmp_path)

    def fail(*args, **kwargs):
        raise KeyError("Spalte 17")

    monkeypatch.setattr(import_validation, "load_map", fail)
    issue = errors(check(client, "map", "k.svg", demo_map()))[0]
    assert "KeyError" in issue["message"] and "Spalte 17" in issue["message"] and issue["fix"]


def test_other_faults_answer_with_their_reason(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from outage_visualisation.api import create_app
    from outage_visualisation.workspace import Workspace

    workspace = Workspace(tmp_path)
    client = TestClient(create_app(workspace), base_url="http://127.0.0.1", raise_server_exceptions=False)

    def fail():
        raise OSError("Kein Speicherplatz mehr")

    monkeypatch.setattr(workspace, "clear_plan", fail)
    response = client.delete("/api/plan", headers=CLIENT)
    assert response.status_code == 500 and "Kein Speicherplatz mehr" in response.json()["detail"]


def test_a_typing_error_is_answered_with_the_nearest_identifiers(tmp_path):
    data = workbook([fs("A", circuit="SK-380-DEMO001"), fs("B", circuit="SK-308-DEMO0001")])
    by_row = {i["row"]: i for i in errors(check_plan(tmp_path, data))}
    for row in (2, 3):
        assert "Ähnliche Kennungen" in by_row[row]["fix"] and "'SK-380-DEMO0001'" in by_row[row]["fix"], by_row[row]


def test_thousands_of_faults_in_a_large_map_are_explained_without_stalling(tmp_path):
    import time

    stations = "".join(station(code=f"UA-{n:05}", identifier=f"UA-{n:05}") for n in range(4000))
    sections = "".join(section(f"Z{n}", circuit="SK-1", **{"from": f"UA-{n:05}", "to": f"WEG-{n}"}) for n in range(4000))
    parents = "".join(f'<g id="P{n}" data-type="TR" data-code="T{n}" data-parent="UA-NIX{n}"><circle r="1"/></g>' for n in range(4000))
    client = local(tmp_path)
    started = time.monotonic()
    report = check(client, "map", "k.svg", svg(stations, circuit(sections)))
    assert report["valid"] and report["warnings"] >= 8000
    assert len(errors(check(client, "map", "k.svg", svg(stations, parents)))) == 4000
    assert time.monotonic() - started < 15  # quadratic searching took minutes


def test_thousands_of_unknown_identifiers_are_explained_without_stalling(tmp_path):
    import time

    circuits = "".join(f'<g id="SK-380-{n:05}" data-type="SK" data-code="SK-380-{n:05}" data-voltage="380">'
                       '<path d="M0 0 L1 1"/></g>' for n in range(20_000))
    client = local(tmp_path)
    assert upload(client, "/api/map", "k.svg", svg(circuits)).status_code == 200
    data = workbook([fs(f"M{n}", circuit=f"SK-380-X{n:04}") for n in range(1500)])
    started = time.monotonic()
    assert len(errors(check(client, "plan", "p.xlsx", data))) >= 1500
    assert time.monotonic() - started < 15


def test_duplicates_on_one_line_name_that_line_once(tmp_path):
    twice = station() + station(code="UA-2")
    report = check(local(tmp_path), "map", "k.svg", svg(twice).replace(b"\n", b" "))
    found = next(i["found"] for i in errors(report) if "mehrfach" in i["message"])
    assert found == "2-mal in Zeile 1"
