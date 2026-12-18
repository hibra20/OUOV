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


def test_independent_demo_legs_keep_their_ids_and_are_planned_one_at_a_time():
    from outage_visualisation.demo import demo_map, demo_plan
    from outage_visualisation.svg_map import load_map

    _, index = load_map(demo_map())
    legs = {e.code: e for e in index.elements.values() if e.code.startswith('SK-380-DEMO0003_B')}
    assert len(legs) == 3 and all(e.type == 'SK' and e.parent is None for e in legs.values())
    assert len({tuple(e.stations) for e in legs.values()}) == 3
    assert all(len(e.stations) == 1 for e in legs.values())
    plan = read_plan(demo_plan(), 'demo.xlsx', index)
    assert plan.issues == []
    result = compute(index, plan, view(date(2027, 4, 6), date(2027, 4, 6)))
    leg_ids = {e.id for e in legs.values()}
    assert {key: value for key, value in rings(result).items() if key in leg_ids} == {
        legs['SK-380-DEMO0003_B1'].id: ['FS']}
    for code, leg in legs.items():
        for kind in ['FS', 'ABN', 'IBN']:
            single = read_plan(workbook([fs('ONE', equipment=code, kind=kind)]), 'one.xlsx', index)
            assert single.issues == []
            shown = compute(index, single, view(date(2027, 3, 2), date(2027, 3, 2)))
            assert rings(shown) == {leg.id: [kind]}


def test_without_a_window_everything_is_in_view_except_postponed(index, plan):
    scene = compute(index, plan, view())
    assert "FS-2027-006" not in ids(plan, scene) and len(scene.active) == 7
    shown = compute(index, plan, view(statuses=["Postponed"]))
    assert ids(plan, shown) == ["FS-2027-006"]


def test_rings_are_ordered_from_the_inside_out_and_projects_keep_their_colour(index, plan):
    scene = compute(index, plan, view(date(2027, 7, 1), date(2027, 7, 1), kinds=["FS", "ABN", "IBN", "PROJECT"]))
    found = {h.element_id: h.rings for h in scene.highlights}
    assert [r.kind for r in found["SK-380-DEMO0004"]] == ["IBN", "PROJECT"]
    assert found["UA-DEMO0001"][0].color == "#4338CA"  # a project without any measure


def test_filters_restrict_kind_project_and_operator(index, plan):
    assert rings(compute(index, plan, view(kinds=["IBN"]))) == {"SK-380-DEMO0004": ["IBN"]}
    only = compute(index, plan, view(projects=["P-DISMANTLING"], kinds=["FS", "ABN", "IBN", "PROJECT"]))
    assert ids(plan, only) == ["ABN-2027-001"] and only.active_projects == ["P-DISMANTLING"]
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


def test_the_measure_view_keeps_the_equipment_but_lists_what_does_not_exist(index, plan):
    def absent(day):
        scene = compute(index, plan, view(day, day))
        assert scene.hidden == []
        return {h.element_id: h.reason for h in scene.absent}

    assert absent(date(2027, 3, 1)) == {"SK-380-DEMO0004": "not_yet_commissioned"}
    assert absent(date(2027, 6, 30)) == {"SK-380-DEMO0004": "not_yet_commissioned",
                                         "SK-220-DEMO0003": "decommissioned"}
    assert absent(date(2027, 7, 1)) == {"SK-220-DEMO0003": "decommissioned"}  # exists from the IBN date
    assert compute(index, plan, view(date(2027, 7, 1), date(2027, 7, 1), mode="netzstand")).absent == []


def test_an_abn_stays_highlighted_in_every_later_window(index, plan):
    def marked(day, **extra):
        scene = compute(index, plan, view(day, day, **extra))
        return {h.element_id: [(r.kind, r.sources) for r in h.rings] for h in scene.highlights}

    assert "SK-220-DEMO0003" not in marked(date(2027, 5, 31))
    on_the_day = marked(date(2027, 6, 1))["SK-220-DEMO0003"]
    assert ("ABN", ["ABN-2027-001"]) in on_the_day
    years_later = compute(index, plan, view(date(2035, 1, 1), date(2035, 1, 31)))
    assert years_later.active == []  # the measure itself is long over
    assert [(r.kind, r.sources) for h in years_later.highlights if h.element_id == "SK-220-DEMO0003"
            for r in h.rings] == [("ABN", ["ABN-2027-001"])]
    assert "SK-220-DEMO0003" not in marked(date(2035, 1, 1), kinds=["FS"])
    assert "SK-220-DEMO0003" not in marked(date(2035, 1, 1), operators=["Andere"])


def test_a_new_ibn_ends_the_abn_highlight(index):
    rows = [fs("AUS", circuit="SK-380-DEMO0001", kind="ABN", start=datetime(2027, 2, 1), end=None),
            fs("EIN", circuit="SK-380-DEMO0001", kind="IBN", start=datetime(2027, 9, 1), end=None)]
    plan = read_plan(workbook(rows), "p.xlsx", index)

    def state(day):
        scene = compute(index, plan, view(day, day))
        return [h.reason for h in scene.absent], rings(scene).get("SK-380-DEMO0001")

    assert state(date(2027, 1, 31)) == ([], None)
    assert state(date(2027, 8, 31)) == (["decommissioned"], ["ABN"])
    assert state(date(2027, 9, 1)) == ([], ["IBN"])
    assert state(date(2027, 10, 1)) == ([], None)


def test_removed_equipment_carries_no_highlight(index, plan):
    scene = compute(index, plan, view(date(2027, 6, 10), date(2027, 6, 10), mode="netzstand"))
    assert "SK-220-DEMO0003" not in rings(scene) and "SK-380-DEMO0004" not in rings(scene)


def test_a_removed_station_with_remaining_circuits_is_pointed_out(index):
    rows = [fs("X", equipment="UA-DEMO0005", kind="ABN", end=None)]
    scene = compute(index, read_plan(workbook(rows), "p.xlsx", index),
                    view(date(2027, 12, 1), date(2027, 12, 1), mode="netzstand"))
    assert [h.kind for h in scene.hints] == ["dangling"]
