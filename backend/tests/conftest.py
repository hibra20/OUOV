import io
from datetime import datetime

import pytest
from openpyxl import Workbook

from outage_visualisation.demo import demo_map, demo_plan
from outage_visualisation.excel import read_plan
from outage_visualisation.svg_map import load_map

MEASURE_HEADER = ["Massnahme_ID", "Typ", "Stromkreis_ID", "Equipment_ID", "Beginn", "Ende", "Status",
                  "Projekt_ID", "UENB", "Grund", "Verantwortlich", "Kommentar"]


@pytest.fixture(scope="session")
def index():
    return load_map(demo_map())[1]


@pytest.fixture(scope="session")
def plan(index):
    return read_plan(demo_plan(), "beispielplan.xlsx", index)


def workbook(measures=(), projects=(), links=(), header=MEASURE_HEADER) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Massnahmen"
    for row in (header, *measures):
        sheet.append(list(row))
    for title, head, rows in (("Projekte", ["Projekt_ID", "Projektname", "Farbe", "Status", "Beginn", "Ende"], projects),
                              ("Projekt_Equipment", ["Projekt_ID", "Stromkreis_ID", "Equipment_ID"], links)):
        extra = book.create_sheet(title)
        for row in (head, *rows):
            extra.append(list(row))
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def fs(identifier, circuit=None, equipment=None, start=datetime(2027, 3, 1, 7), end=datetime(2027, 3, 5, 18),
       kind="FS", status="Confirmed"):
    return [identifier, kind, circuit, equipment, start, end, status]
