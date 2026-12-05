"""Looking into the files: the plan as the table it is, and a map as the graph of its structure."""

from outage_visualisation.demo import drawing, demo_plan

from .conftest import fs, workbook
from .test_api import local, upload
from .test_reasons import HEAD, circuit, section, station, svg


def network(client):
    """The demo network as drawn (its ids read as codes) with the demo plan."""
    assert upload(client, "/api/map", "netz.svg", drawing()).status_code == 200
    assert upload(client, "/api/plan", "p.xlsx", demo_plan()).status_code == 200


def sheet(answer, name):
    return next(s for s in answer["sheets"] if s["name"] == name)


def test_the_stored_plan_is_given_as_tables_with_the_row_numbers_of_excel(tmp_path):
    client = local(tmp_path)
    assert client.get("/api/plan/table").status_code == 404
    network(client)
    answer = client.get("/api/plan/table").json()
    measures = sheet(answer, "Massnahmen")
    assert measures["measures"] and not sheet(answer, "Projekte")["measures"]
    assert measures["headers"][:3] == ["Massnahme_ID", "Typ", "Stromkreis_ID"] and "FS_ID" in measures["headers"]
    plan = client.get("/api/plan").json()
    rows = dict((number, cells) for number, cells in measures["rows"])
    for measure in plan["measures"]:
        for target in measure["targets"]:
            assert rows[target["row"]][0] == measure["id"]
    assert all(len(cells) == len(measures["headers"]) for _, cells in measures["rows"])
    assert sheet(answer, "Projekte")["rows"]
    assert answer["filename"].endswith(".xlsx")


def test_a_refused_workbook_can_be_looked_at_as_it_is(tmp_path):
    data = workbook([fs("A", circuit="NIX", start="bald"), [None], fs("B", circuit="SK-380-DEMO0001")])
    client = local(tmp_path)  # no map needed to read cells
    answer = upload(client, "/api/table", "p.xlsx", data).json()
    measures = sheet(answer, "Massnahmen")
    assert [number for number, _ in measures["rows"]] == [2, 4]  # empty rows are left out, numbers stay
    assert measures["rows"][0][1][2] == "NIX" and measures["rows"][0][1][4] == "bald"
    assert measures["rows"][1][1][4] == "01.03.2027 07:00"


def test_an_unreadable_workbook_gives_the_reason_instead_of_a_table(tmp_path):
    response = upload(local(tmp_path), "/api/table", "p.xlsx", b"a;b\n1;2\n")
    assert response.status_code == 422 and "CSV" in response.json()["detail"]


def test_looking_needs_the_client_header(tmp_path):
    client = local(tmp_path)
    for path in ("/api/table", "/api/graph"):
        assert client.post(path, files={"file": ("x", b"x")}).status_code == 403


def by(graph, key):
    return next(n for n in graph["nodes"] if n["key"] == key)


def joined(graph, source, kind):
    return {e["target"] for e in graph["edges"] if e["source"] == source and e["kind"] == kind}


def test_the_loaded_map_is_given_as_a_graph(tmp_path):
    client = local(tmp_path)
    assert client.get("/api/map/graph").status_code == 404
    network(client)
    graph = client.get("/api/map/graph").json()
    assert graph["problems"] == [] and graph["title"].startswith("Beispielnetz")
    assert all(n["state"] == "ok" for n in graph["nodes"])
    busbar = by(graph, "SS-DEMO0001-380")
    assert joined(graph, busbar["key"], "teil") == {"UA-DEMO0001"} and busbar["x"] and busbar["y"]
    branch = "SK-380-DEMO0001_1"
    assert joined(graph, branch, "stromkreis") == {"SK-380-DEMO0001"}
    assert joined(graph, branch, "von") | joined(graph, branch, "nach") == {"SS-DEMO0001-380", "SS-DEMO0002-380"}
    assert by(graph, "UA-DEMO0001")["name"] == "Nordhafen" and by(graph, "UA-DEMO0001")["line"] > 1


def test_a_refused_map_still_gives_a_graph_that_shows_what_is_wrong(tmp_path):
    broken = svg(station(), circuit(section("Z1", circuit="SK-1", **{"from": "SS-UA-1", "to": "WEG"})),
                 '<g id="halb" data-type="UA"><line x1="1e999" y1="0" x2="1" y2="1"/></g>\n',
                 head='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9">\n')
    graph = upload(local(tmp_path), "/api/graph", "k.svg", broken).json()
    assert any("data-schema" in p["message"] for p in graph["problems"])
    assert by(graph, "halb")["state"] == "unvollstaendig" and by(graph, "halb")["problems"]
    ghost = by(graph, "fehlt:WEG")
    assert ghost["state"] == "fehlt" and joined(graph, "Z1", "nach") == {ghost["key"]}
    assert by(graph, "Z1")["state"] == "problem"
    assert by(graph, "SK-1")["attributes"]["data-voltage"] == "380"


def test_a_file_that_is_no_xml_gives_no_graph_but_the_reason(tmp_path):
    graph = upload(local(tmp_path), "/api/graph", "k.svg", HEAD.encode() + b"<g>").json()
    assert graph["nodes"] == [] and "kein lesbares SVG" in graph["problems"][0]["message"]
    assert upload(local(tmp_path), "/api/graph", "k.svg", demo_plan()).json()["problems"]
    assert upload(local(tmp_path), "/api/graph", "k.svg", drawing()).json()["nodes"]


def test_stations_legs_and_sections_take_the_voltage_they_belong_to(tmp_path):
    client = local(tmp_path)
    network(client)
    graph = client.get("/api/map/graph").json()
    assert by(graph, "UA-DEMO0001")["voltage"] == 380  # the higher of its busbars
    assert by(graph, "UA-DEMO0005")["voltage"] == 220
    assert by(graph, "TR-DEMO0001")["voltage"] is None or by(graph, "TR-DEMO0001")["voltage"] in (220, 380)
    for key in ("SK-380-DEMO0003_B1", "SK-380-DEMO0003_1", "VS-DEMO0001"):
        assert by(graph, key)["voltage"] == 380, key


# ------------------------------------------------------------------ plan and map as one graph

def with_plan(client):
    answer = client.get("/api/plan/graph")
    assert answer.status_code == 200, answer.text
    return answer.json()


def element(graph, identifier):
    return next(n for n in graph["nodes"] if n["id"] == identifier)


def test_measures_and_projects_are_nodes_joined_to_their_equipment(tmp_path):
    client = local(tmp_path)
    assert client.get("/api/plan/graph").status_code == 404
    network(client)
    graph = with_plan(client)
    plan = client.get("/api/plan").json()
    keys = {n["key"] for n in graph["nodes"]}
    assert all(e["source"] in keys and e["target"] in keys for e in graph["edges"])
    for measure in plan["measures"]:
        node = by(graph, f"plan:m:{measure['id']}")
        assert node["type"] == measure["type"] and node["sheet"] == "Massnahmen" and node["row"]
        targets = joined(graph, node["key"], "betrifft")
        for target in measure["targets"]:
            assert element(graph, target["element_id"])["key"] in targets
    for project in plan["projects"]:
        node = by(graph, f"plan:p:{project['id']}")
        assert node["type"] == "PROJECT" and node["name"] == project["name"]
        assert {element(graph, i)["key"] for i in project["element_ids"]} <= joined(graph, node["key"], "umfasst")
        members = [m for m in plan["measures"] if m["project_id"] == project["id"]]
        assert all(node["key"] in joined(graph, f"plan:m:{m['id']}", "projekt") for m in members)
    first = by(graph, f"plan:m:{plan['measures'][0]['id']}")
    assert first["attributes"]["Beginn"] and first["attributes"]["Zeilen"] and first["state"] == "ok"


def test_a_refused_workbook_shows_in_the_graph_what_leads_nowhere(tmp_path):
    client = local(tmp_path)
    data = workbook([fs("A", circuit="NIX-1", start="bald"), fs("B", circuit="SK-380-DEMO0001") + ["P-NIX"],
                     fs("B", equipment="SS-NIX")])
    assert upload(client, "/api/plan/graph", "p.xlsx", data).status_code == 404  # needs a map
    network(client)
    graph = upload(client, "/api/plan/graph", "p.xlsx", data).json()
    first = by(graph, "plan:m:A")
    assert first["state"] == "problem" and any("kein Datum" in p for p in first["problems"])
    assert joined(graph, "plan:m:A", "betrifft") == {"fehlt:NIX-1"}
    assert by(graph, "fehlt:NIX-1")["state"] == "fehlt"
    second = by(graph, "plan:m:B")
    assert second["attributes"]["Zeilen"] == "3, 4"
    assert joined(graph, "plan:m:B", "betrifft") == {element(graph, "SK-380-DEMO0001")["key"], "fehlt:SS-NIX"}
    assert joined(graph, "plan:m:B", "projekt") == {"fehlt:P-NIX"}
    assert any(p["sheet"] == "Massnahmen" for p in graph["problems"])


def test_the_graph_with_a_plan_needs_the_client_header(tmp_path):
    assert local(tmp_path).post("/api/plan/graph", files={"file": ("x", b"x")}).status_code == 403
