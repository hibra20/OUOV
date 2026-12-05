"""Maps and plans may be as large as they are: the program sets no size or count limits.
What it costs is memory and time on the user's own computer."""

import io
import os
import zipfile
from datetime import datetime, timedelta
from random import Random
from time import perf_counter

from openpyxl import load_workbook

from outage_visualisation.demo import demo_map, demo_plan
from outage_visualisation.excel import read_plan
from outage_visualisation.model import TIMEZONE, Measure
from outage_visualisation.myop import DiscussionRequest
from outage_visualisation.scene import ViewFilter, _simultaneous, compute

from .conftest import fs, workbook
from .test_api import upload
from .test_hostile_plan import edited, rewritten
from .test_myop import loaded

MB = 1024 * 1024


def test_a_map_of_many_megabytes_is_loaded(tmp_path):
    client, _ = loaded(tmp_path)
    large = demo_map().replace(b"</svg>", b"<desc>" + b"x" * (32 * MB) + b"</desc></svg>")
    report = upload(client, "/api/imports/validate/map", "gross.svg", large).json()
    assert report["valid"], report["checks"]
    assert upload(client, "/api/map", "gross.svg", large).status_code == 200


def test_a_workbook_of_many_megabytes_is_loaded(tmp_path):
    client, _ = loaded(tmp_path)
    large = rewritten(demo_plan(), {"xl/media/anhang.bin": os.urandom(11 * MB),
                                    "xl/media/leer.bin": bytes(90 * MB)})  # more than 80 MB unpacked
    response = upload(client, "/api/plan", "gross.xlsx", large)
    assert response.status_code == 200, response.text


def test_every_row_of_a_long_plan_is_read(index):
    circuit = next(e.id for e in index.elements.values() if e.type == "SK")
    data = workbook(measures=[fs(f"FS-{n}", circuit=circuit) for n in range(20_500)])
    plan = read_plan(data, "lang.xlsx", index)
    assert len(plan.measures) == 20_500 and plan.issues == []


def test_a_wide_measure_sheet_keeps_all_its_columns(tmp_path):
    client, _ = loaded(tmp_path)

    def wide(book):
        sheet = book["Massnahmen"]
        for column in range(sheet.max_column + 1, 601):
            sheet.cell(1, column, f"Zusatz {column}")
        sheet.cell(2, 600, "bleibt")

    response = upload(client, "/api/plan", "breit.xlsx", edited(demo_plan(), wide))
    assert response.status_code == 200, response.text
    stored = load_workbook(io.BytesIO(client.get("/api/plan.xlsx").content))
    assert stored["Massnahmen"].cell(2, 600).value == "bleibt"


def test_large_merged_ranges_are_accepted(tmp_path):
    client, _ = loaded(tmp_path)

    def merged(value):
        return value.replace(b"</sheetData>", b'</sheetData><mergeCells count="1"><mergeCell ref="N1:CZ3000"/></mergeCells>')

    response = upload(client, "/api/plan", "verbunden.xlsx", rewritten(demo_plan(), {"xl/worksheets/sheet1.xml": merged}))
    assert response.status_code == 200, response.text


def test_merged_cells_where_the_new_columns_go_do_not_stop_the_import(tmp_path):
    client, _ = loaded(tmp_path)

    def merged(book):
        sheet = book["Massnahmen"]
        after = sheet.max_column + 1
        sheet.cell(3, after - 1, "Notiz")
        sheet.merge_cells(start_row=3, end_row=3, start_column=after - 1, end_column=after + 2)
        sheet.merge_cells("A200:C201")  # below the data: stays as it is

    response = upload(client, "/api/plan", "verbunden.xlsx", edited(demo_plan(), merged))
    assert response.status_code == 200, response.text
    sheet = load_workbook(io.BytesIO(client.get("/api/plan.xlsx").content))["Massnahmen"]
    assert [str(r) for r in sheet.merged_cells.ranges] == ["A200:C201"]
    assert "Notiz" in [c.value for c in sheet[3]]


def test_a_change_of_very_many_dates_at_once_is_possible():
    change = {"fs_id": "x", "revision": 0, "start": datetime(2027, 1, 1), "end": datetime(2027, 1, 2)}
    assert len(DiscussionRequest(meeting_id="m", changes=[change] * 20_001).changes) == 20_001


def outages(index, rows):
    plan = read_plan(workbook(rows), "p.xlsx", index)
    started = perf_counter()
    scene = compute(index, plan, ViewFilter())
    return scene, perf_counter() - started


def test_very_many_overlapping_measures_are_gathered_without_dropping_any(index):
    rows = [fs(f"F{n:04}", circuit="SK-380-DEMO0001") for n in range(1500)]
    scene, seconds = outages(index, rows)
    overlaps = [h for h in scene.hints if h.kind == "overlap"]
    assert len(overlaps) == 1 and overlaps[0].element_ids == ["SK-380-DEMO0001"]
    assert overlaps[0].measure_ids == [f"F{n:04}" for n in range(1500)]
    assert "1500 Maßnahmen" in overlaps[0].message
    assert seconds < 2


def test_many_measures_one_after_the_other_stay_single_pairs(index):
    day = datetime(2027, 1, 1)
    rows = [fs(f"F{n:03}", circuit="SK-380-DEMO0001", start=day + timedelta(days=10 * n),
               end=day + timedelta(days=10 * n + 1)) for n in range(100)]
    rows.append(fs("QUER", circuit="SK-380-DEMO0001", start=day + timedelta(days=500), end=day + timedelta(days=501)))
    overlaps = [h for h in outages(index, rows)[0].hints if h.kind == "overlap"]
    assert [sorted(h.measure_ids) for h in overlaps] == [["F050", "QUER"]]


def test_network_hints_stay_quick_with_very_many_outages(index):
    day = datetime(2027, 1, 1)
    # two parallel circuits with thousands of outages that never meet
    rows = [fs(f"{side}{n}", circuit=circuit, start=day + timedelta(hours=48 * n + shift),
               end=day + timedelta(hours=48 * n + shift + 1))
            for side, circuit, shift in (("A", "SK-380-DEMO0001", 0), ("B", "SK-380-DEMO0002", 24))
            for n in range(4000)]
    plan = read_plan(workbook(rows), "p.xlsx", index)
    started = perf_counter()
    scene = compute(index, plan, ViewFilter())
    assert perf_counter() - started < 2
    assert not [h for h in scene.hints if h.kind == "parallel_circuits"]


def test_the_common_moment_is_the_same_as_found_by_trying_every_one():
    random = Random(7)
    day = datetime(2027, 1, 1, tzinfo=TIMEZONE)

    def plain(options):
        for moment in sorted({m.start for group in options for m in group}):
            chosen = [next((m for m in group if m.start <= moment <= m.end), None) for group in options]
            if all(chosen):
                return chosen
        return None

    for _ in range(300):
        options = []
        for group in range(random.randint(1, 4)):
            made = []
            for n in range(random.randint(1, 6)):
                start = day + timedelta(days=random.randint(0, 40))
                made.append(Measure(id=f"{group}-{n}", type="FS", status="Confirmed", start=start,
                                    end=start + timedelta(days=random.randint(0, 9))))
            options.append(made)
        wanted, found = plain(options), _simultaneous(options)
        assert (wanted and [m.id for m in wanted]) == (found and [m.id for m in found])
