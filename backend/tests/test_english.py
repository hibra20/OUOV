"""What the program writes is English; what was written in German before still loads."""

import io
import re
from datetime import datetime
from pathlib import Path

from defusedxml.ElementTree import fromstring
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from outage_visualisation.api import create_app
from outage_visualisation.demo import demo_map, demo_plan
from outage_visualisation.excel import read_plan
from outage_visualisation.figma_tree import check, restructure
from outage_visualisation.svg_map import load_map
from outage_visualisation.svg_structure import warnings
from outage_visualisation.workspace import Workspace

NS = "{http://www.w3.org/2000/svg}"
LEGACY = Path(__file__).parent / "data" / "german-layers.svg"
UUID = re.compile(r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# words the program used to write; station names such as Steinbrück are names, not language
GERMAN = re.compile(
    r"\b(Leitungen|Werke|Grossgeraete|Grenzen|Legende|mastknoten|Netzkarte|Netz\d|Beispiel\w*|Massnahme\w*|"
    r"Projekte|Betriebsmittel|Anleitung|Stromkreis\w*|Beginn|Ende|Typ|Grund|Verantwortlich|Kommentar|"
    r"Kabel\b|Bein|rot|und|oder|nicht|der|die|das|mit|auf|frei)\b")


def test_the_template_is_in_english():
    book = load_workbook(io.BytesIO(demo_plan()))
    assert book.sheetnames == ["Measures", "Projects", "Project_Equipment", "Equipment", "Guide"]
    headers = {name: [cell.value for cell in book[name][1]] for name in book.sheetnames}
    assert headers["Measures"] == ["Measure_ID", "Type", "Circuit_ID", "Equipment_ID", "Start", "End", "Status",
                                   "Project_ID", "TSO", "Reason", "Responsible", "Comment"]
    assert headers["Projects"] == ["Project_ID", "Project_Name", "Color", "Status", "Start", "End"]
    assert headers["Project_Equipment"] == ["Project_ID", "Circuit_ID", "Equipment_ID"]
    assert headers["Equipment"] == ["Equipment_ID", "Type", "Name", "Voltage_kV", "Circuit_ID", "Stations",
                                    "Operator", "UUID"]
    assert headers["Guide"] == ["Field", "Meaning"]
    texts = [str(c.value) for sheet in book for row in sheet.iter_rows() for c in row if isinstance(c.value, str)]
    assert [t for t in texts if GERMAN.search(t)] == []


def test_the_example_map_is_in_english():
    text = demo_map().decode("utf-8")
    assert GERMAN.findall(text) == []
    assert 'id="Lines_380"' in text and 'id="Stations_380"' in text and 'id="Network-Map-1-SVG"' in text
    _, index = load_map(demo_map())
    assert [e.name for e in index.elements.values() if GERMAN.search(e.name)] == []


def test_line_layers_hold_named_containers_of_flat_equipment_groups():
    root = fromstring(demo_map())
    layers = [g for g in root.iter(f"{NS}g") if g.get("data-name", "") in ("Lines_220", "Lines_380")]
    assert len(layers) == 2
    containers = [child for layer in layers for child in layer]
    assert sorted(c.get("id") for c in containers) == ["LK1", "LK2", "LK3", "LK4", "LK5", "LK6"]
    for container in containers:
        assert not container.get("data-type") and len(container)
        for equipment in container:
            assert UUID.fullmatch(equipment.get("id")) and equipment.get("data-type") == "SK"
            assert any(c.get("data-part") == "voltage" for c in equipment)  # its vectors, directly
            assert not any(e.get("data-type") for e in equipment.iter() if e is not equipment)


def test_maps_with_the_earlier_german_layer_names_load_and_keep_their_ids():
    data = LEGACY.read_bytes()
    assert b"Leitungen 380" in data  # the fixture is what the program wrote before
    assert [i for i in check(data) if i.severity == "error"] == []
    _, before = load_map(data)
    sorted_again = restructure(data).svg
    _, after = load_map(sorted_again)
    assert set(after.elements) == set(before.elements)
    assert b'data-name="Lines_380"' in sorted_again and b"Leitungen" not in sorted_again
    assert b'data-name="Station frames"' in sorted_again and b"Werke" not in sorted_again
    assert set(UUID.findall(sorted_again.decode())) == set(UUID.findall(data.decode()))
    assert check(sorted_again) == [] and warnings(sorted_again) == []


def test_drawn_objects_keep_the_ids_derived_under_the_german_names():
    source = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" data-schema="gridplanner-svg/1">'
              b'<g data-name="Leitungen 220"><path d="M0 0 L9 9"/></g>'
              b'<g data-name="Werke_380"><rect x="1" y="1" width="2" height="2"/></g>'
              b'<g data-name="Grossgeraete"><circle cx="5" cy="5" r="1"/></g>'
              b'<g data-name="Werke frame"><g><rect x="1" y="1" width="2" height="2"/></g></g></svg>')
    english = (source.replace(b"Leitungen 220", b"Lines_220").replace(b"Werke_380", b"Stations_380")
               .replace(b"Grossgeraete", b"Large equipment").replace(b"Werke frame", b"Station frames"))
    for data in (source, english):
        assert re.findall(r'id="(_[0-9a-f-]{36})"', restructure(data).svg.decode()) == [
            "_15181fc2-20fe-5fdc-9e43-fc01b04da090", "_a6572346-0fca-5675-bdf0-20c02bcdc003",
            "_64987663-74d8-5775-973a-3c503322a8a4", "_c35a49fd-6a4f-52fb-947a-e20f86e05782"]


def test_workbooks_with_the_earlier_german_headings_still_import(index):
    book = Workbook()
    sheet = book.active
    sheet.title = "Massnahmen"
    sheet.append(["Massnahme_ID", "Typ", "Stromkreis_ID", "Equipment_ID", "Beginn", "Ende", "Status",
                  "Projekt_ID", "UENB", "Grund", "Verantwortlich", "Kommentar"])
    sheet.append(["M1", "Freischaltung", "SK-380-DEMO0001", None, datetime(2027, 3, 1, 7),
                  datetime(2027, 3, 5, 18), "Bestätigt", "P1", "Amprion", "Seil", "Muster", "ok"])
    projects = book.create_sheet("Projekte")
    projects.append(["Projekt_ID", "Projektname", "Farbe", "Status", "Beginn", "Ende"])
    projects.append(["P1", "Alt", "#112233", "Approved", "01.01.2027", "31.12.2027"])
    links = book.create_sheet("Projekt_Equipment")
    links.append(["Projekt_ID", "Stromkreis_ID", "Equipment_ID"])
    links.append(["P1", "SK-380-DEMO0001", None])
    out = io.BytesIO()
    book.save(out)

    plan = read_plan(out.getvalue(), "alt.xlsx", index)

    assert plan.issues == []
    [measure] = plan.measures
    assert (measure.id, measure.type, measure.status, measure.tso, measure.reason) == (
        "M1", "FS", "Confirmed", "Amprion", "Seil")
    assert [(p.name, p.color, len(p.element_ids)) for p in plan.projects] == [("Alt", "#112233", 1)]


def test_downloads_and_archived_files_have_english_names(tmp_path):
    client = TestClient(create_app(Workspace(tmp_path)), base_url="http://127.0.0.1",
                        headers={"X-Outage-Visualisation-Client": "test"})
    assert client.post("/api/demo").status_code == 200
    template = client.get("/api/template.xlsx").headers["content-disposition"]
    assert template == 'attachment; filename="gridhorizon-plan-template.xlsx"'
    workspace = Workspace(tmp_path / "closing")
    workspace.set_map(demo_map(), "map.svg")
    workspace.map_filename = None  # a saved state that lost the name of its map
    workspace.reset()
    assert [p.name for p in (tmp_path / "closing" / "history").iterdir() if p.name.endswith("network-map.svg")]
