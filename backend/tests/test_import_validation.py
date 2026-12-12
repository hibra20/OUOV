import io
from copy import copy

from openpyxl import load_workbook
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils.cell import range_boundaries

from outage_visualisation.demo import demo_map, demo_plan
from .test_api import CLIENT, upload, client
from .conftest import workbook, fs


def test_preview_is_read_only_and_only_validated_files_can_be_applied(client):
    report = upload(client, '/api/imports/validate/map', 'netz.svg', demo_map())
    assert report.status_code == 200
    assert report.json()['valid']
    assert client.get('/api/health').json()['map'] is False
    identifier = report.json()['id']
    applied = client.post(f'/api/imports/{identifier}/apply', headers=CLIENT)
    assert applied.status_code == 200, applied.text
    assert applied.json()['map']['title'].startswith('Beispielnetz')
    assert client.post(f'/api/imports/{identifier}/apply', headers=CLIENT).status_code == 409
    invalid = upload(client, '/api/imports/validate/plan', 'kaputt.xlsx', b'kein Excel')
    assert invalid.status_code == 200
    assert invalid.json()['valid'] is False and invalid.json()['id'] is None
    assert client.get('/api/plan').json() is None
    valid = upload(client, '/api/imports/validate/plan', 'SharePoint-Plan.xlsx', demo_plan()).json()
    assert valid['valid']
    assert client.get('/api/plan').json() is None
    result = client.post(f"/api/imports/{valid['id']}/apply", headers=CLIENT)
    assert result.status_code == 200 and result.json()['plan']['filename'] == 'SharePoint-Plan.xlsx'
    assert 'SharePoint-Plan.xlsx' in client.get('/api/plan.xlsx').headers['Content-Disposition']


def test_shadow_decoration_does_not_block_preview_or_import(client):
    from .test_figma import GOOD, NS, layer, first_line
    from xml.etree import ElementTree as ET

    root = ET.fromstring(GOOD)
    line = first_line(layer(root, 'Netzkarte-Netz1-SVG'))
    shadow = ET.SubElement(line, f'{NS}g', {'id': 'shadow'})
    ET.SubElement(shadow, f'{NS}path', {'id': line.get('id'), 'd': 'M0 0 L9 0'})
    report = upload(client, '/api/imports/validate/map', 'shadow.svg', ET.tostring(root)).json()
    assert report['valid'] and report['errors'] == 0
    assert any(i['severity'] == 'warning' and 'Schatten' in i['message'] for i in report['issues'])
    applied = client.post(f"/api/imports/{report['id']}/apply", headers=CLIENT)
    assert applied.status_code == 200, applied.text
    assert 'id="shadow"' not in applied.json()['map']['svg']


def test_legacy_crossings_do_not_block_preview_or_import(client):
    from .test_figma import GOOD, NS, layer, first_line
    from xml.etree import ElementTree as ET

    root = ET.fromstring(GOOD)
    line = first_line(layer(root, 'Netzkarte-Netz1-SVG'))
    hop = ET.SubElement(line, f'{NS}g', {'class': 'crossing', 'id': line.get('id')})
    ET.SubElement(hop, f'{NS}path', {'id': line.get('id'), 'd': 'M0 0 L9 0'})
    report = upload(client, '/api/imports/validate/map', 'legacy-crossing.svg', ET.tostring(root)).json()
    assert report['valid'] and report['errors'] == 0
    assert any(i['severity'] == 'warning' and 'Kreuzungsbogen' in i['message'] for i in report['issues'])
    applied = client.post(f"/api/imports/{report['id']}/apply", headers=CLIENT)
    assert applied.status_code == 200, applied.text
    assert 'class="crossing"' not in applied.json()['map']['svg']


def test_invalid_rows_block_the_new_import_and_keep_the_current_plan(client):
    client.post('/api/demo', headers=CLIENT)
    before = client.get('/api/plan').json()
    data = workbook(measures=[fs('FS-UNGÜLTIG', circuit='UNBEKANNT')])
    report = upload(client, '/api/imports/validate/plan', 'fehler.xlsx', data).json()
    assert not report['valid'] and report['errors'] > 0
    assert any(i['row'] == 2 and i['kind'] == 'missing' for i in report['issues'])
    assert report['id'] is None
    assert client.get('/api/plan').json() == before
    bad_map = upload(client, '/api/imports/validate/map', 'falsch.svg', b'<svg/>').json()
    assert not bad_map['valid']
    assert client.get('/api/plan').json() == before


def test_cancelled_and_outdated_previews_cannot_replace_the_workspace(client):
    client.post('/api/demo', headers=CLIENT)
    first = upload(client, '/api/imports/validate/plan', 'plan.xlsx', demo_plan()).json()
    assert client.delete(f"/api/imports/{first['id']}", headers=CLIENT).status_code == 204
    assert client.post(f"/api/imports/{first['id']}/apply", headers=CLIENT).status_code == 409
    second = upload(client, '/api/imports/validate/plan', 'plan.xlsx', demo_plan()).json()
    client.delete('/api/plan', headers=CLIENT)
    assert client.post(f"/api/imports/{second['id']}/apply", headers=CLIENT).status_code == 409
    assert client.get('/api/plan').json() is None
    assert upload(client, '/api/imports/validate/map', 'falsch.xlsx', demo_map()).json()['valid'] is False
    assert client.post('/api/imports/validate/map').status_code == 403


def test_reset_discards_pending_imports_and_requires_a_new_map(client):
    client.post('/api/demo', headers=CLIENT)
    preview = upload(client, '/api/imports/validate/plan', 'plan.xlsx', demo_plan()).json()
    assert preview['valid']
    assert client.delete('/api/workspace', headers=CLIENT).status_code == 204
    assert client.post(f"/api/imports/{preview['id']}/apply", headers=CLIENT).status_code == 409
    assert upload(client, '/api/plan', 'plan.xlsx', demo_plan()).status_code == 422
    assert client.get('/api/plan').json() is None
    assert client.delete('/api/workspace', headers=CLIENT).status_code == 204


def test_sharepoint_table_identity_columns_style_and_original_cells_survive_roundtrip(client):
    client.post('/api/demo', headers=CLIENT)
    book = load_workbook(io.BytesIO(demo_plan()))
    sheet = book['Massnahmen']
    table = Table(displayName='SharePoint_Freischaltungen', ref=sheet.dimensions)
    table.tableStyleInfo = TableStyleInfo(name='TableStyleMedium9', showRowStripes=True, showFirstColumn=True)
    sheet.add_table(table)
    original_values = [[c.value for c in row] for row in sheet]
    original_styles = [[copy(c._style) for c in row] for row in sheet]
    source = io.BytesIO(); book.save(source)
    report = upload(client, '/api/imports/validate/plan', 'MYOP SharePoint.xlsx', source.getvalue()).json()
    assert report['valid'], report
    assert client.post(f"/api/imports/{report['id']}/apply", headers=CLIENT).status_code == 200
    exported = client.get('/api/plan.xlsx').content
    output = load_workbook(io.BytesIO(exported))
    result = output['Massnahmen']
    restored_table = result.tables['SharePoint_Freischaltungen']
    assert restored_table.tableStyleInfo == table.tableStyleInfo
    assert range_boundaries(restored_table.ref) == (1, 1, 20, sheet.max_row)
    assert [c.name for c in restored_table.tableColumns[:12]] == original_values[0]
    assert len(restored_table.tableColumns) == 20
    assert restored_table.autoFilter.ref == restored_table.ref
    for r, row in enumerate(original_values, 1):
        for c, value in enumerate(row, 1):
            assert result.cell(r, c).value == value
            assert result.cell(r, c)._style == original_styles[r-1][c-1]
    assert output['MYOP Discussion History'].tables
    imported = upload(client, '/api/imports/validate/plan', 'MYOP SharePoint.xlsx', exported).json()
    assert imported['valid'], imported
    assert client.post(f"/api/imports/{imported['id']}/apply", headers=CLIENT).status_code == 200
    second = load_workbook(io.BytesIO(client.get('/api/plan.xlsx').content))
    assert second['Massnahmen'].tables['SharePoint_Freischaltungen'].ref == restored_table.ref
    assert len(second['Massnahmen'].tables['SharePoint_Freischaltungen'].tableColumns) == 20


def test_sharepoint_query_connection_metadata_is_retained(client):
    from zipfile import ZipFile, ZIP_DEFLATED
    from xml.etree import ElementTree as ET
    client.post('/api/demo', headers=CLIENT)
    book = load_workbook(io.BytesIO(demo_plan()))
    sheet = book['Massnahmen']
    sheet.add_table(Table(displayName='SharePoint_Query', ref=sheet.dimensions,
                          tableType='queryTable', connectionId=7))
    buffer = io.BytesIO(); book.save(buffer)
    ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    relns = 'http://schemas.openxmlformats.org/package/2006/relationships'
    connections = f'<connections xmlns="{ns}"><connection id="7" name="SharePoint source" type="4" refreshedVersion="6"/></connections>'.encode()
    query = f'<queryTable xmlns="{ns}" name="SharePoint_Query" connectionId="7"/>'.encode()
    relation = f'<Relationships xmlns="{relns}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/queryTable" Target="../queryTables/queryTable1.xml"/></Relationships>'.encode()
    source = io.BytesIO()
    with ZipFile(io.BytesIO(buffer.getvalue())) as archive, ZipFile(source, 'w', ZIP_DEFLATED) as output:
        for item in archive.infolist():
            value = archive.read(item.filename)
            if item.filename == 'xl/_rels/workbook.xml.rels':
                root = ET.fromstring(value)
                ET.SubElement(root, f'{{{relns}}}Relationship', Id='sourceQuery', Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/connections', Target='connections.xml')
                value = ET.tostring(root)
            if item.filename == '[Content_Types].xml':
                root = ET.fromstring(value)
                types_ns = 'http://schemas.openxmlformats.org/package/2006/content-types'
                for name, kind in [('connections', 'connections'), ('queryTables/queryTable1', 'queryTable')]:
                    ET.SubElement(root, f'{{{types_ns}}}Override', PartName=f'/xl/{name}.xml', ContentType=f'application/vnd.openxmlformats-officedocument.spreadsheetml.{kind}+xml')
                value = ET.tostring(root)
            output.writestr(item, value)
        output.writestr('xl/connections.xml', connections)
        output.writestr('xl/queryTables/queryTable1.xml', query)
        output.writestr('xl/tables/_rels/table1.xml.rels', relation)
    report = upload(client, '/api/imports/validate/plan', 'SharePoint_Query.xlsx', source.getvalue()).json()
    assert report['valid'], report
    assert client.post(f"/api/imports/{report['id']}/apply", headers=CLIENT).status_code == 200
    for _ in range(2):
        exported = client.get('/api/plan.xlsx').content
        with ZipFile(io.BytesIO(exported)) as archive:
            assert archive.read('xl/connections.xml') == connections
            assert archive.read('xl/queryTables/queryTable1.xml') == query
            assert archive.read('xl/tables/_rels/table1.xml.rels') == relation
            assert any(r.attrib['Type'].endswith('/connections') for r in ET.fromstring(archive.read('xl/_rels/workbook.xml.rels')))
            assert any(r.attrib.get('PartName') == '/xl/queryTables/queryTable1.xml' for r in ET.fromstring(archive.read('[Content_Types].xml')))
        assert load_workbook(io.BytesIO(exported))['Massnahmen'].tables['SharePoint_Query'].connectionId == 7
        assert upload(client, '/api/plan', 'SharePoint_Query.xlsx', exported).status_code == 200
