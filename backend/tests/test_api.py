import pytest
from fastapi.testclient import TestClient

from outage_visualisation.api import create_app
from outage_visualisation.demo import demo_map, demo_plan
from outage_visualisation.workspace import Workspace

CLIENT = {"X-Outage-Visualisation-Client": "test"}


@pytest.fixture()
def client(tmp_path):
    return local(tmp_path)


def local(root):
    return TestClient(create_app(Workspace(root)), base_url="http://127.0.0.1")


def upload(client, path, name, data):
    return client.post(path, files={"file": (name, data)}, headers=CLIENT)


def test_load_map_and_plan_and_compute_a_view(client):
    assert client.get("/api/map").status_code == 404
    assert upload(client, "/api/plan", "p.xlsx", demo_plan()).status_code == 422  # no map yet
    loaded = upload(client, "/api/map", "netz.svg", demo_map()).json()
    assert loaded["title"].startswith("Example network")
    assert {f"SK-380-DEMO0003_B{i}" for i in (1, 2, 3)} <= {e["code"] for e in loaded["elements"]}
    plan = upload(client, "/api/plan", "p.xlsx", demo_plan()).json()
    assert len(plan["measures"]) == 8 and plan["issues"] == []
    scene = client.post("/api/scene", json={"start": "2027-04-06", "end": "2027-04-06"}, headers=CLIENT).json()
    codes = {e["id"]: e["code"] for e in loaded["elements"]}
    assert codes[scene["highlights"][0]["element_id"]].startswith(("SK-", "TR-", "UA-"))
    assert scene["active_projects"] == []
    assert all(ring["kind"] != "PROJECT" for highlight in scene["highlights"] for ring in highlight["rings"])
    with_projects = client.post("/api/scene", json={"start": "2027-07-01", "end": "2027-07-01",
                                "kinds": ["FS", "ABN", "IBN", "PROJECT"]}, headers=CLIENT).json()
    assert with_projects["active_projects"]
    assert any(ring["kind"] == "PROJECT" for highlight in with_projects["highlights"] for ring in highlight["rings"])
    assert client.get("/api/template.xlsx").content[:2] == b"PK"
    assert client.post("/api/scene", json={"start": "2027-04-06", "end": "2027-04-01"}, headers=CLIENT).status_code == 422


def test_changes_need_the_client_header_and_a_known_host(client):
    assert client.post("/api/demo").status_code == 403
    assert client.delete("/api/plan").status_code == 403
    assert client.delete("/api/workspace").status_code == 403
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


def test_a_refused_file_leaves_the_loaded_one_in_place(client):
    client.post("/api/demo", headers=CLIENT)
    assert upload(client, "/api/map", "x.svg", b"<svg/>").status_code == 422
    assert upload(client, "/api/plan", "x.xlsx", b"nope").status_code == 422
    assert client.get("/api/health").json()["plan"] is True


def test_map_and_plan_survive_a_restart_and_imports_are_kept(tmp_path):
    first = local(tmp_path)
    first.post("/api/demo", headers=CLIENT)
    before = first.get("/api/plan").json()
    second = local(tmp_path)
    assert second.get("/api/plan").json() == before
    assert second.delete("/api/plan", headers=CLIENT).status_code == 204
    assert second.get("/api/plan").json() is None
    assert len(list((tmp_path / "history").iterdir())) == 2  # map and workbook stay


def test_map_source_filename_survives_restart(tmp_path):
    first = local(tmp_path)
    loaded = upload(first, '/api/map', 'Mein-Netz.svg', demo_map())
    assert loaded.status_code == 200
    assert loaded.json()['filename'] == 'Mein-Netz.svg'
    assert local(tmp_path).get('/api/map').json()['filename'] == 'Mein-Netz.svg'
