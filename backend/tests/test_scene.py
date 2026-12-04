from datetime import date, datetime

from outage_visualisation.excel import read_plan
from outage_visualisation.scene import ViewFilter, compute

from .conftest import fs, workbook


def view(first=None, last=None, **extra):
    return ViewFilter(start=first, end=last, **extra)


def rings(scene):
    return {h.element_id: [r.kind for r in h.rings] for h in scene.highlights}


def ids(plan, scene):
    return [plan.measures[i].id for i in scene.active]


def test_the_window_selects_overlapping_measures(index, plan):
    scene = compute(index, plan, view(date(2027, 4, 6), date(2027, 4, 6)))
    assert ids(plan, scene) == ["FS-2027-003"]
    assert rings(scene)["SK-380-DEMO0003_B1"] == ["FS"]  # one leg only
    assert "SK-380-DEMO0003" not in rings(scene)


def test_without_a_window_everything_is_in_view_except_postponed(index, plan):
    scene = compute(index, plan, view())
    assert "FS-2027-006" not in ids(plan, scene) and len(scene.active) == 7
    shown = compute(index, plan, view(statuses=["Postponed"]))
    assert ids(plan, shown) == ["FS-2027-006"]


def test_rings_are_ordered_from_the_inside_out_and_projects_keep_their_colour(index, plan):
    scene = compute(index, plan, view(date(2027, 7, 1), date(2027, 7, 1)))
    found = {h.element_id: h.rings for h in scene.highlights}
    assert [r.kind for r in found["SK-380-DEMO0004"]] == ["IBN", "PROJECT"]
    assert found["UA-DEMO0001"][0].color == "#4338CA"  # a project without any measure


def test_filters_restrict_kind_project_and_operator(index, plan):
    assert rings(compute(index, plan, view(kinds=["IBN"]))) == {"SK-380-DEMO0004": ["IBN"]}
    only = compute(index, plan, view(projects=["P-RUECKBAU"]))
    assert ids(plan, only) == ["ABN-2027-001"] and only.active_projects == ["P-RUECKBAU"]
    assert compute(index, plan, view(operators=["Andere"])).highlights == []


def test_parallel_circuits_out_at_the_same_time_are_pointed_out(index, plan):
    hints = compute(index, plan, view(date(2027, 3, 1), date(2027, 3, 31))).hints
    assert [h.kind for h in hints] == ["parallel_circuits"]
    assert hints[0].measure_ids == ["FS-2027-001", "FS-2027-002"]
    assert compute(index, plan, view(date(2027, 3, 8), date(2027, 3, 12))).hints == []  # only one of them


def test_a_station_with_all_circuits_out_is_pointed_out(index, plan):
    hints = compute(index, plan, view(date(2027, 4, 20), date(2027, 4, 20))).hints
    isolated = [h for h in hints if h.kind == "station_isolated"]
    assert [h.element_ids[0] for h in isolated] == ["UA-DEMO0005"]


def test_a_leg_outage_only_cuts_off_the_station_it_reaches(index):
    rows = [fs("L", equipment="SK-380-DEMO0003_B1"), fs("A", circuit="SK-380-DEMO0001"),
            fs("B", circuit="SK-380-DEMO0002")]
    scene = compute(index, read_plan(workbook(rows), "p.xlsx", index), view())
    assert "UA-DEMO0002" in [h.element_ids[0] for h in scene.hints if h.kind == "station_isolated"]
    rows[0] = fs("L", equipment="SK-380-DEMO0003_B2")  # a leg that does not reach Weidenfeld
    scene = compute(index, read_plan(workbook(rows), "p.xlsx", index), view())
    assert "UA-DEMO0002" not in [h.element_ids[0] for h in scene.hints if h.kind == "station_isolated"]


def test_overlapping_measures_on_contained_equipment_are_reported(index):
    rows = [fs("WHOLE", circuit="SK-380-DEMO0003"), fs("LEG", equipment="SK-380-DEMO0003_B2"),
            fs("LATER", circuit="SK-380-DEMO0003", start=datetime(2027, 8, 1), end=datetime(2027, 8, 2))]
    scene = compute(index, read_plan(workbook(rows), "p.xlsx", index), view())
    overlaps = [h for h in scene.hints if h.kind == "overlap"]
    assert [sorted(h.measure_ids) for h in overlaps] == [["LEG", "WHOLE"]]
    assert overlaps[0].element_ids == ["SK-380-DEMO0003_B2"]


def test_network_state_removes_decommissioned_and_not_yet_built_equipment(index, plan):
    def gone(day, **extra):
        scene = compute(index, plan, view(day, day, mode="netzstand", **extra))
        return {h.element_id: h.reason for h in scene.hidden}

    assert gone(date(2027, 3, 1)) == {"SK-380-DEMO0004": "not_yet_commissioned"}
    assert gone(date(2027, 6, 1)) == {"SK-380-DEMO0004": "not_yet_commissioned",
                                      "SK-220-DEMO0003": "decommissioned"}
    assert gone(date(2027, 7, 1)) == {"SK-220-DEMO0003": "decommissioned"}
    assert gone(date(2027, 7, 1), kinds=["FS"]) == {"SK-220-DEMO0003": "decommissioned"}
    assert compute(index, plan, view(date(2027, 3, 1), date(2027, 3, 1))).hidden == []


def test_removed_equipment_carries_no_highlight(index, plan):
    scene = compute(index, plan, view(date(2027, 6, 10), date(2027, 6, 10), mode="netzstand"))
    assert "SK-220-DEMO0003" not in rings(scene) and "SK-380-DEMO0004" not in rings(scene)


def test_a_removed_station_with_remaining_circuits_is_pointed_out(index):
    rows = [fs("X", equipment="UA-DEMO0005", kind="ABN", end=None)]
    scene = compute(index, read_plan(workbook(rows), "p.xlsx", index),
                    view(date(2027, 12, 1), date(2027, 12, 1), mode="netzstand"))
    assert [h.kind for h in scene.hints] == ["dangling"]
