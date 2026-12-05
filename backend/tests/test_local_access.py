"""Who else on this machine gets at the program and its files (security audit 2026-12-04,
points 10 to 12 and the notes on the local server)."""

import asyncio
import os
import socket
import stat
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from outage_visualisation import __main__ as program
from outage_visualisation import offline, peers, places
from outage_visualisation.api import create_app
from outage_visualisation.demo import demo_map, demo_plan
from outage_visualisation.security import Guard
from outage_visualisation.server import Server, _bind
from outage_visualisation.workspace import Workspace, safe_name

SESSION = "X-Outage-Visualisation-Session"
CLIENT = {"X-Outage-Visualisation-Client": "test"}
posix = pytest.mark.skipif(sys.platform == "win32", reason="file modes are a POSIX matter")


def keyed(tmp_path, **options) -> TestClient:
    app = create_app(Workspace(tmp_path), key="s3cret", port=4711, **options)
    return TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False)


def enter(client: TestClient) -> str:
    entry = client.get("/?key=s3cret", follow_redirects=False)
    assert entry.status_code == 303, entry.text
    address, token = entry.headers["location"].split("#sitzung=")
    assert address == "/" and len(token) > 30
    return token


def test_the_cookie_alone_does_not_reach_the_data(tmp_path):
    client = keyed(tmp_path)
    token = enter(client)
    refused = client.get("/api/health")  # as another port of this address could replay it
    assert refused.status_code == 401 and "Startprogramm" in refused.json()["detail"]
    assert client.get("/api/health", headers={SESSION: "geraten"}).status_code == 401
    assert client.get("/api/health", headers={SESSION: token}).status_code == 200
    client.cookies.clear()
    assert client.get("/api/health", headers={SESSION: token}).status_code == 401


def test_cookies_of_other_local_pages_do_not_lock_the_session_out(tmp_path):
    client = keyed(tmp_path)
    token = enter(client)
    held = client.cookies["ov_session_4711"]
    client.cookies.clear()
    foreign = f'namenlos; a{{b}}=1; x="; ov_session_4711={held}; ov:{{}}=2'
    assert client.get("/api/health", headers={"cookie": foreign, SESSION: token}).status_code == 200


def test_nothing_but_http_gets_past_the_guard():
    reached, sent = [], []

    async def app(scope, receive, send):
        reached.append(scope["type"])

    async def receive():
        return {"type": "websocket.connect"}

    async def send(message):
        sent.append(message)

    guard = Guard(app, key="k", port=1)
    asyncio.run(guard({"type": "websocket", "path": "/", "headers": []}, receive, send))
    assert reached == [] and sent[0]["type"] == "websocket.close"
    asyncio.run(guard({"type": "lifespan"}, receive, send))
    assert reached == ["lifespan"]


# local address, remote address and user of two connections, as Linux lists them
TCP = """  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode
   0: 0100007F:B9FF 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 1 1
   1: 0100007F:D431 0100007F:B9FF 01 00000000:00000000 00:00000000 00000000  1001        0 2 1
   2: 0100007F:B9FF 0100007F:D431 01 00000000:00000000 00:00000000 00000000  1000        0 3 1
"""
TCP6 = """  sl  local_address                         remote_address                        st tx rx tr when retrnsmt uid
   0: 0000000000000000FFFF00000100007F:D432 0000000000000000FFFF00000100007F:B9FF 01 00:00 00:00 00 1002 0 4
"""


@pytest.mark.skipif(sys.byteorder != "little", reason="the tables are written in the machine's byte order")
def test_the_owner_of_the_other_end_is_found():
    server = ("127.0.0.1", 0xB9FF)
    assert peers.owner(TCP, ("127.0.0.1", 0xD431), server) == 1001
    assert peers.owner(TCP6, ("127.0.0.1", 0xD432), server) == 1002
    assert peers.owner(TCP, ("127.0.0.1", 0xD499), server) is None
    assert peers.owner("kaputt\nzeile", ("127.0.0.1", 1), server) is None


def test_another_user_cannot_spend_the_key(tmp_path, monkeypatch):
    mine = [False]
    monkeypatch.setattr(peers, "same_user", lambda peer, own: mine[0])
    client = keyed(tmp_path)
    assert client.get("/?key=s3cret", follow_redirects=False).status_code == 401
    mine[0] = True
    enter(client)  # still unspent


def mode(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def loaded(root) -> Workspace:
    workspace = Workspace(root)
    workspace.set_map(demo_map(), "netz.svg")
    workspace.set_plan(demo_plan(), "plan.xlsx")
    return workspace


@pytest.fixture()
def open_umask():
    old = os.umask(0o022)
    yield
    os.umask(old)


@posix
def test_stored_files_are_for_their_owner_only(tmp_path, open_umask):
    root = tmp_path / "neu"
    loaded(root)
    assert mode(root) == 0o700 and mode(root / "history") == 0o700
    files = [p for p in root.rglob("*") if p.is_file()]
    assert len(files) >= 6 and {mode(p) for p in files} == {0o600}


@posix
def test_files_of_an_earlier_version_are_closed_but_a_chosen_folder_stays(tmp_path, open_umask):
    loaded(tmp_path / "w")
    for path in [tmp_path / "w", *(tmp_path / "w").rglob("*")]:
        path.chmod(0o755 if path.is_dir() else 0o644)
    Workspace(tmp_path / "w")
    assert mode(tmp_path / "w") == 0o755  # a folder the user named is theirs to arrange
    assert mode(tmp_path / "w" / "history") == 0o700
    assert {mode(tmp_path / "w" / n) for n in ("map.svg", "map.json", "plan.xlsx", "plan.json")} == {0o600}


@posix
def test_the_programs_own_data_folder_is_closed_even_if_it_exists(tmp_path, monkeypatch, open_umask):
    monkeypatch.setattr(places, "data_dir", lambda: tmp_path / "daten")
    (tmp_path / "daten").mkdir(mode=0o755)
    Workspace(tmp_path / "daten")
    assert mode(tmp_path / "daten") == 0o700


def test_long_names_fit_into_the_file_system(tmp_path):
    name = "漢" * 150 + ".xlsx"
    assert len(safe_name(name).encode()) <= 200 and safe_name(name).endswith(".xlsx")
    workspace = Workspace(tmp_path)
    workspace.set_map(demo_map(), name.replace("xlsx", "svg"))
    workspace.set_plan(demo_plan(), name)
    workspace.reset()


def test_no_temporary_file_stays_behind(tmp_path):
    (tmp_path / "plan.xlsx.neu").write_bytes(b"fremd")
    loaded(tmp_path)
    assert (tmp_path / "plan.xlsx.neu").read_bytes() == b"fremd"
    assert [p.name for p in tmp_path.glob(".*")] == []


@posix
def test_the_log_is_private_and_does_not_follow_a_link(tmp_path, monkeypatch, open_umask):
    victim = tmp_path / "wichtig.txt"
    victim.write_text("bleibt")
    folder = tmp_path / "log"
    folder.mkdir()
    (folder / "protokoll.txt").symlink_to(victim)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    program._keep_output(folder)
    print("neu", flush=True)
    log = folder / "protokoll.txt"
    assert victim.read_text() == "bleibt" and not log.is_symlink()
    assert log.read_text() == "neu\n" and mode(log) == 0o600


class _Stop(Exception):
    pass


def browser_run(monkeypatch, capsys, *, console, announce, opened=True):
    server = SimpleNamespace(address="http://127.0.0.1:1/?key=GEHEIM", moved=False,
                             start=lambda: None, stop=lambda: None)

    def wait(self, timeout=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(program.webbrowser, "open", lambda address: opened)
    monkeypatch.setattr(program.threading.Event, "wait", wait)
    monkeypatch.setattr(program.sys, "platform", "linux")
    program._in_browser(server, announce=announce, console=console)
    return capsys.readouterr().out


def test_the_key_is_not_written_into_a_log_when_the_browser_has_it(monkeypatch, capsys):
    assert "GEHEIM" not in browser_run(monkeypatch, capsys, console=False, announce=True)


@pytest.mark.parametrize("case", [{"console": True, "announce": True},
                                  {"console": False, "announce": False},
                                  {"console": False, "announce": True, "opened": False}])
def test_the_address_is_shown_where_it_is_needed(monkeypatch, capsys, case):
    assert "GEHEIM" in browser_run(monkeypatch, capsys, **case)


def test_development_mode_wants_its_port_and_says_that_it_is_open(tmp_path, monkeypatch, capsys):
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    port = taken.getsockname()[1]
    with pytest.raises(OSError):
        _bind(port, strict=True)
    other = _bind(port)
    assert other.getsockname()[1] != port
    other.close()
    moved = Server(Workspace(tmp_path), port=port)
    assert moved.moved and moved.port != port
    moved.socket.close()
    taken.close()
    monkeypatch.setattr(program, "forbid_network", lambda: None)
    monkeypatch.setattr(program, "DEV_PORT", 0, raising=False)  # whatever holds 8000 here
    monkeypatch.setattr(program.Server, "run", lambda self: None)
    program.main(["--dev", "--workspace", str(tmp_path)])
    assert "ohne Sitzungsschlüssel" in capsys.readouterr().err


def test_a_packaged_program_has_no_development_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(program, "forbid_network", lambda: None)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(program, "DEV_PORT", 0, raising=False)
    monkeypatch.setattr(program.Server, "run", lambda self: pytest.fail("served without a key"))
    with pytest.raises(SystemExit):
        program.main(["--dev", "--workspace", str(tmp_path)])


def test_the_window_saves_only_what_the_interface_exports(tmp_path):
    stored = []
    app = create_app(Workspace(tmp_path), save=lambda name, data: stored.append(name) or True)
    client = TestClient(app, base_url="http://127.0.0.1")
    for name in ("karte.svg", "karte.PNG", "plan.xlsx"):
        assert client.post(f"/api/save?name={name}", headers=CLIENT, content=b"x").status_code == 200
    for name in ("start.cmd", "x.xlsx.exe", "svg"):
        assert client.post(f"/api/save?name={name}", headers=CLIENT, content=b"x").status_code == 422
    assert stored == ["karte.svg", "karte.PNG", "plan.xlsx"]


def test_the_server_stops_if_the_window_cannot_be_made(tmp_path, monkeypatch):
    stopped = []

    def fails(*args, **kwargs):
        raise RuntimeError("kein Fenster")

    fake = SimpleNamespace(create_window=fails, start=lambda *a, **k: None, FileDialog=None)
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.delitem(sys.modules, "outage_visualisation.desktop", raising=False)
    from outage_visualisation import desktop

    monkeypatch.setattr(desktop.Server, "stop", lambda self: stopped.append(True) or
                        setattr(self._server, "should_exit", True))
    with pytest.raises(RuntimeError, match="kein Fenster"):
        desktop.run(Workspace(tmp_path), port=0)
    assert stopped == [True]
    sys.modules.pop("outage_visualisation.desktop", None)


@pytest.mark.parametrize("host, local", [
    ("127.0.0.1", True), ("127.5.4.3", True), ("::1", True), ("localhost", True), (b"localhost", True),
    ("127.0.0.1.example.org", False), ("127.example.org", False), ("0.0.0.0", False), ("", False),
    ("192.0.2.1", False),
])
def test_only_loopback_addresses_count_as_local(host, local):
    assert offline._local(host) is local


@pytest.mark.parametrize("event, args", [
    ("socket.gethostbyaddr", ("192.0.2.1",)),
    ("socket.getnameinfo", (("192.0.2.1", 80),)),
])
def test_names_of_foreign_addresses_are_not_looked_up(event, args):
    with pytest.raises(PermissionError):
        offline._check(event, args)
