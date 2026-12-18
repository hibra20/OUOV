from datetime import datetime

from outage_visualisation.comparison import compare
from outage_visualisation.excel import read_plan
from .conftest import fs, workbook
from .test_api import CLIENT, local, upload


def test_added_removed_and_shifted_measures_and_changed_projects(index):
    old = read_plan(workbook([fs('SHIFT', circuit='SK-380-DEMO0001'), fs('GONE', circuit='SK-380-DEMO0002')],
                            projects=[['P1', 'Before', '#112233', 'Approved']]), 'before.xlsx', index)
    new = read_plan(workbook([fs('SHIFT', circuit='SK-380-DEMO0001', start=datetime(2027, 4, 1), end=datetime(2027, 4, 5)),
                             fs('NEW', circuit='SK-380-DEMO0003')], projects=[['P1', 'After', '#112233', 'Approved']]), 'after.xlsx', index)
    result = compare(old, new)
    changes = {c['id']: c for c in result['changes']}
    assert {k: c['change'] for k, c in changes.items()} == {'SHIFT': 'changed', 'GONE': 'removed', 'NEW': 'added', 'P1': 'changed'}
    assert changes['SHIFT']['fields'] == ['start', 'end']
    assert changes['P1']['fields'] == ['name']
    assert compare(new, new)['changes'] == []


def test_comparison_does_not_replace_data_and_archive_access_stays_inside_history(tmp_path):
    client = local(tmp_path)
    client.post('/api/demo', headers=CLIENT)
    before = client.get('/api/plan').json()
    old = workbook([fs('OTHER', circuit='SK-380-DEMO0001')])
    assert client.post('/api/plan/compare', files={'file': ('old.xlsx', old)}).status_code == 403
    result = upload(client, '/api/plan/compare', 'old.xlsx', old)
    assert result.status_code == 200 and result.json()['changes']
    assert client.get('/api/plan').json() == before
    versions = client.get('/api/plan/versions').json()
    assert versions
    assert client.get(f"/api/plan/versions/{versions[0]['id']}/compare").status_code == 200
    (tmp_path / 'outside.xlsx').write_bytes(old)
    (tmp_path / 'history' / 'link.xlsx').symlink_to(tmp_path / 'outside.xlsx')
    assert client.get('/api/plan/versions/link.xlsx/compare').status_code == 404
    assert all(v['id'] != 'link.xlsx' for v in client.get('/api/plan/versions').json())


def test_ambiguous_repeated_ids_are_not_guessed_and_myop_comparison_is_explicit(index):
    old = read_plan(workbook([fs('REPEAT', circuit='SK-380-DEMO0001'),
                            fs('REPEAT', circuit='SK-380-DEMO0002', start=datetime(2027, 6, 1), end=datetime(2027, 6, 5))]), 'old.xlsx', index)
    new = old.model_copy(deep=True)
    for m in new.measures:
        m.fs_id += '-new'
    answer = compare(old, new)
    assert len(answer['changes']) == 4 and answer['notes']
    assert {c['change'] for c in answer['changes']} == {'added', 'removed'}
    new = old.model_copy(deep=True)
    new.measures[0].myop_start = new.measures[0].start.replace(day=2)
    assert compare(old, new, discussed=False)['changes'] == []
    assert compare(old, new, discussed=True)['changes'][0]['fields'] == ['start']


def test_full_plan_notices_include_the_actual_overlap_and_follow_revisions(tmp_path):
    client = local(tmp_path)
    client.post('/api/demo', headers=CLIENT)
    first = client.get('/api/plan/notices').json()
    parallel = next(h for h in first['hints'] if h['kind'] == 'parallel_circuits' and set(h['measure_ids']) == {'FS-2027-001', 'FS-2027-002'})
    assert (parallel['start'], parallel['end']) == ('2027-03-15', '2027-03-19')
    assert client.get('/api/plan/notices').json() == first
    client.delete('/api/plan', headers=CLIENT)
    assert client.get('/api/plan/notices').status_code == 409
