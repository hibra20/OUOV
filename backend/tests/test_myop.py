import io
from copy import copy
from datetime import datetime, timedelta
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from openpyxl.styles import Font

from outage_visualisation.api import create_app
from outage_visualisation.demo import demo_plan
from outage_visualisation.workspace import Workspace
from .test_api import CLIENT, upload


def loaded(tmp_path):
    workspace = Workspace(tmp_path)
    client = TestClient(create_app(workspace), base_url="http://127.0.0.1")
    client.post('/api/demo', headers=CLIENT)
    return client, workspace


def start(client):
    response = client.post('/api/myop/meetings', headers=CLIENT, json={
        'date': '2027-03-03', 'title': 'MYOP März', 'modified_by': 'Anna Beispiel', 'participants': 'Anna, Ben'})
    assert response.status_code == 200, response.text
    plan = response.json()
    return plan, plan['meetings'][-1]['id']


def change(m, days=8):
    return {'fs_id': m['fs_id'], 'revision': m['revision'],
            'start': (datetime.fromisoformat(m['myop_start'] or m['start']) + timedelta(days=days)).isoformat(),
            'end': (datetime.fromisoformat(m['myop_end'] or m['end']) + timedelta(days=days)).isoformat()}


def post(client, meeting, changes=(), kind='confirmed', comment='Mit Projekt abgestimmt', **extra):
    return client.post('/api/myop/discussion', headers=CLIENT, json={
        'meeting_id': meeting, 'kind': kind, 'changes': list(changes), 'comment': comment, **extra})


def test_confirmed_changes_roundtrip_restart_and_preserve_original_cells(tmp_path):
    client, workspace = loaded(tmp_path)
    book = load_workbook(io.BytesIO(demo_plan()))
    extra = book.create_sheet('Eigene Auswertung')
    extra['A1'] = '=SUM(1,2)'
    extra['A2'] = 'Unverändert'
    extra['A2'].font = Font(bold=True, color='123456')
    book['Massnahmen']['M1'] = 'Zusatzdaten'
    book['Massnahmen']['M2'] = '=SUM(2,3)'
    source = io.BytesIO(); book.save(source)
    assert upload(client, '/api/plan', 'quelle.xlsx', source.getvalue()).status_code == 200
    before, meeting = start(client)
    fs = [m for m in before['measures'] if m['type'] == 'FS'][:2]
    result = post(client, meeting, [change(m) for m in fs]).json()
    for original in fs:
        m = next(m for m in result['measures'] if m['fs_id'] == original['fs_id'])
        assert (m['start'], m['end']) == (original['start'], original['end'])
        assert m['revision'] == 1
        assert datetime.fromisoformat(m['myop_end']) - datetime.fromisoformat(m['myop_start']) == datetime.fromisoformat(m['end']) - datetime.fromisoformat(m['start'])
    m = next(m for m in result['measures'] if m['fs_id'] == fs[0]['fs_id'])
    assert post(client, meeting, [change(m, -2)]).status_code == 200
    assert post(client, meeting, kind='comment', changes=[], fs_id=m['fs_id'], comment='Zweiter Kommentar').status_code == 200
    assert post(client, meeting, kind='open', changes=[], project_id='P-01', comment='Rückfrage').status_code == 409  # unknown ID
    project = before['projects'][0]['id']
    assert post(client, meeting, kind='open', changes=[], project_id=project, comment='Rückfrage').status_code == 200
    assert client.post(f'/api/myop/meetings/{meeting}/end', headers=CLIENT).status_code == 200
    final = client.get('/api/plan').json()
    exported = client.get('/api/plan.xlsx').content
    output = load_workbook(io.BytesIO(exported), data_only=False)
    assert output['Eigene Auswertung']['A1'].value == '=SUM(1,2)'
    assert copy(output['Eigene Auswertung']['A2'].font) == copy(book['Eigene Auswertung']['A2'].font)
    assert output['Massnahmen']['M2'].value == '=SUM(2,3)'
    assert {'MYOP Discussion History', 'MYOP Meeting Summary', 'MYOP Meetings'}.issubset(output.sheetnames)
    assert '03.03.2027' in next(c.value for c in output['Massnahmen'][2] if c.column > 13 and isinstance(c.value, str) and 'Anna Beispiel:' in c.value)
    # Both original dates and the append-only event list survive every export/import.
    restored = upload(client, '/api/plan', 'myop.xlsx', exported)
    assert restored.status_code == 200, restored.text
    for key in ('measures', 'meetings', 'discussion_history', 'row_order'):
        assert restored.json()[key] == final[key]
    restarted = Workspace(tmp_path).plan.model_dump(mode='json')
    for key in ('measures', 'meetings', 'discussion_history', 'row_order'):
        assert restarted[key] == final[key]


def test_reset_closes_both_files_after_archiving_the_complete_myop_stand(tmp_path):
    client, workspace = loaded(tmp_path)
    plan, meeting = start(client)
    fs = next(m for m in plan['measures'] if m['type'] == 'FS')
    assert post(client, meeting, [change(fs)]).status_code == 200
    assert post(client, meeting, kind='comment', fs_id=fs['fs_id'], comment='Noch abstimmen').status_code == 200
    final = client.get('/api/plan').json()
    original_archives = {path: path.read_bytes() for path in (tmp_path / 'history').iterdir()}
    final_workbook = (tmp_path / 'plan.xlsx').read_bytes()
    final_svg = (tmp_path / 'map.svg').read_bytes()

    assert client.delete('/api/workspace', headers=CLIENT).status_code == 204
    assert client.get('/api/map').status_code == 404
    assert client.get('/api/plan').json() is None
    assert client.get('/api/health').json()['map'] is False
    assert client.get('/api/health').json()['plan'] is False
    for name in ('map.svg', 'map.json', 'plan.xlsx', 'plan.json'):
        assert not (tmp_path / name).exists()
    restarted = Workspace(tmp_path)
    assert restarted.index is None and restarted.plan is None and restarted.problem is None
    for path, content in original_archives.items():
        assert path.read_bytes() == content
    snapshots = [path for path in (tmp_path / 'history').iterdir() if path not in original_archives]
    assert {path.suffix for path in snapshots} == {'.svg', '.xlsx'}
    assert next(path for path in snapshots if path.suffix == '.xlsx').read_bytes() == final_workbook
    assert next(path for path in snapshots if path.suffix == '.svg').read_bytes() == final_svg
    # A new selection can recover the archived discussion and revised dates.
    assert upload(client, '/api/map', 'netz.svg', final_svg).status_code == 200
    restored = upload(client, '/api/plan', 'archiv.xlsx', final_workbook).json()
    for key in ('measures', 'meetings', 'discussion_history', 'row_order'):
        assert restored[key] == final[key]


def test_reset_keeps_active_data_if_archiving_fails(tmp_path, monkeypatch):
    client, workspace = loaded(tmp_path)
    before = client.get('/api/plan').json()
    def failed_archive(*args):
        raise OSError('Archiv nicht verfügbar')
    monkeypatch.setattr(workspace, '_archive', failed_archive)
    import pytest
    with pytest.raises(OSError, match='Archiv nicht verfügbar'):
        client.delete('/api/workspace', headers=CLIENT)
    assert client.get('/api/plan').json() == before
    assert Workspace(tmp_path).plan is not None
    assert client.get('/api/map').status_code == 200


def test_proposal_batch_conflict_validation_and_append_only(tmp_path):
    client, workspace = loaded(tmp_path)
    plan, meeting = start(client)
    fs = [m for m in plan['measures'] if m['type'] == 'FS'][:2]
    proposed = post(client, meeting, [change(fs[0])], kind='proposal').json()
    assert proposed['measures'] == plan['measures']
    assert proposed['discussion_history'][:-1] == plan['discussion_history']
    assert proposed['discussion_history'][-1]['kind'] == 'proposal'
    bad = change(fs[1]); bad['revision'] = 7
    response = post(client, meeting, [change(fs[0]), bad])
    assert response.status_code == 409
    assert client.get('/api/plan').json() == proposed
    bad = change(fs[0]); bad['end'] = '2000-01-01T00:00:00+01:00'
    assert post(client, meeting, [bad]).status_code == 409
    assert client.get('/api/plan').json() == proposed
    assert post(client, meeting, [change(fs[0])]).status_code == 200
    assert post(client, meeting, [change(fs[0])]).status_code == 409
    assert client.post('/api/myop/meetings', headers=CLIENT, json={'date': '2027-03-03', 'title': 'Zwei', 'modified_by': 'B'}).status_code == 409
    assert post(client, meeting, kind='comment', comment='', fs_id=fs[0]['fs_id']).status_code == 409
    client.post(f'/api/myop/meetings/{meeting}/end', headers=CLIENT)
    assert post(client, meeting, kind='comment', fs_id=fs[0]['fs_id']).status_code == 409
    assert client.post('/api/myop/discussion', json={}).status_code == 403


def test_scene_uses_selected_planning_state_and_order_survives_roundtrip(tmp_path):
    client, _ = loaded(tmp_path)
    plan, meeting = start(client)
    m = next(m for m in plan['measures'] if m['type'] == 'FS')
    i = plan['measures'].index(m)
    assert post(client, meeting, [change(m, 1000)]).status_code == 200
    view = {'start': m['start'][:10], 'end': m['end'][:10]}
    original = client.post('/api/scene', json={**view, 'planning_state': 'original'}, headers=CLIENT).json()
    discussed = client.post('/api/scene', json={**view, 'planning_state': 'myop'}, headers=CLIENT).json()
    assert i in original['active'] and i not in discussed['active']
    order = [m['fs_id'] for m in reversed(plan['measures'])]
    response = client.put('/api/myop/order', headers=CLIENT, json={'fs_ids': order})
    assert response.status_code == 200, response.text
    assert response.json()['row_order'] == order
    assert client.put('/api/myop/order', headers=CLIENT, json={'fs_ids': order[:-1]}).status_code == 409
    exported = client.get('/api/plan.xlsx').content
    assert upload(client, '/api/plan', 'myop.xlsx', exported).json()['row_order'] == order


def test_unchanged_excel_formula_results_survive_myop_saves(tmp_path):
    client, _ = loaded(tmp_path)
    source = demo_plan()
    # Model an Excel-authored date formula including its cached serial date.
    from xml.etree import ElementTree as ET
    ns = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    buffer = io.BytesIO()
    with ZipFile(io.BytesIO(source)) as archive, ZipFile(buffer, 'w', ZIP_DEFLATED) as result:
        for item in archive.infolist():
            value = archive.read(item.filename)
            if item.filename == 'xl/worksheets/sheet1.xml':
                tree = ET.fromstring(value)
                cell = next(c for c in tree.iter(ns + 'c') if c.attrib['r'] == 'E2')
                formula = ET.Element(ns + 'f'); formula.text = 'DATE(2027,3,8)+7/24'
                cell.insert(0, formula)
                value = ET.tostring(tree)
            result.writestr(item, value)
    source = buffer.getvalue()
    before = load_workbook(io.BytesIO(source), data_only=True)['Massnahmen']['E2'].value
    assert upload(client, '/api/plan', 'formel.xlsx', source).status_code == 200
    plan, meeting = start(client)
    m = next(m for m in plan['measures'] if m['type'] == 'FS')
    assert post(client, meeting, [change(m)]).status_code == 200
    exported = client.get('/api/plan.xlsx').content
    assert load_workbook(io.BytesIO(exported), data_only=False)['Massnahmen']['E2'].value == '=DATE(2027,3,8)+7/24'
    assert load_workbook(io.BytesIO(exported), data_only=True)['Massnahmen']['E2'].value == before
    expected = client.get('/api/plan').json()
    restored = upload(client, '/api/plan', 'formel-myop.xlsx', exported)
    assert restored.status_code == 200
    assert restored.json()['measures'] == expected['measures']


def test_older_workbook_cannot_erase_meeting_history_or_revert_confirmed_dates(tmp_path):
    client, _ = loaded(tmp_path)
    before, meeting = start(client)
    old_export = client.get('/api/plan.xlsx').content
    fs = next(m for m in before['measures'] if m['type'] == 'FS')
    assert post(client, meeting, [change(fs)]).status_code == 200
    assert post(client, meeting, kind='comment', fs_id=fs['fs_id'], comment='Bleibt erhalten').status_code == 200
    latest = client.get('/api/plan').json()
    imported = upload(client, '/api/plan', 'alter-stand.xlsx', old_export)
    assert imported.status_code == 200, imported.text
    for key in ('measures', 'discussion_history', 'meetings'):
        assert imported.json()[key] == latest[key]
    # The original source without MYOP columns also keeps the existing discussion.
    raw = upload(client, '/api/plan', 'quelle.xlsx', demo_plan())
    assert raw.status_code == 200, raw.text
    for key in ('measures', 'discussion_history', 'meetings'):
        assert raw.json()[key] == latest[key]
    tampered = load_workbook(io.BytesIO(client.get('/api/plan.xlsx').content))
    tampered['MYOP Discussion History'].cell(len(latest['discussion_history']) + 1, 13).value = 'Überschrieben'
    data = io.BytesIO(); tampered.save(data)
    rejected = upload(client, '/api/plan', 'veraendert.xlsx', data.getvalue())
    assert rejected.status_code == 422
    assert client.get('/api/plan').json()['discussion_history'] == latest['discussion_history']


def test_distinct_periods_get_stable_fs_ids_and_shared_targets_remain_linked(tmp_path):
    from .conftest import workbook, fs
    client, workspace = loaded(tmp_path)
    # Use equipment identifiers from the loaded demo map.
    circuits = [e.id for e in workspace.index.elements.values() if e.type == 'SK']
    source = workbook(measures=[
        fs('FS-GLEICH', circuit=circuits[0]), fs('FS-GLEICH', circuit=circuits[1]),
        fs('FS-GLEICH', circuit=circuits[0], start=datetime(2027, 5, 1, 7), end=datetime(2027, 5, 3, 18)),
    ])
    imported = upload(client, '/api/plan', 'teile.xlsx', source)
    assert imported.status_code == 200
    plan = imported.json()
    assert len(plan['measures']) == 2
    assert len({m['fs_id'] for m in plan['measures']}) == 2
    assert len(plan['measures'][0]['targets']) == 2
    plan, meeting = start(client)
    assert post(client, meeting, [change(plan['measures'][0])]).status_code == 200
    final = client.get('/api/plan').json()
    restored = upload(client, '/api/plan', 'teile-myop.xlsx', client.get('/api/plan.xlsx').content)
    assert restored.json()['measures'] == final['measures']
    assert restored.json()['discussion_history'] == final['discussion_history']
    client.delete('/api/plan', headers=CLIENT)
    archives = sorted((workspace.root / 'history').glob('*MYOP-*'))
    assert archives
    from outage_visualisation.excel import read_plan
    assert read_plan(archives[-1].read_bytes(), archives[-1].name, workspace.index).discussion_history
