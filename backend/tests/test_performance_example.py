"""The public-grid converter must produce a clean import, not only a readable SVG."""
import csv
import hashlib
import importlib.util
from pathlib import Path
import xml.etree.ElementTree as ET

from outage_visualisation.import_validation import ImportValidation
from outage_visualisation.workspace import Workspace


def test_public_grid_converter_uses_valid_layers_and_retains_nominal_voltages(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location('prepare_performance_grid', root / 'tools/prepare_performance_grid.py')
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    source = tmp_path / 'source'
    source.mkdir()
    tables = {
        'buses.csv': [
            ['bus_id', 'voltage', 'x', 'y', 'country', 'dc'],
            ['bus-400', 400, 10, 50, 'DE', 'f'], ['bus-225', 225, 11, 51, 'FR', 'f'],
        ],
    }
    for family, column in [('lines', 'line_id'), ('links', 'link_id'),
                           ('transformers', 'transformer_id'), ('converters', 'converter_id')]:
        tables[family + '.csv'] = [
            [column, 'bus0', 'bus1', 'voltage', 'geometry', 'underground'],
            [family + '-1', 'bus-400', 'bus-225', 400, 'LINESTRING (10 50, 11 51)', 'f'],
        ]
    checksums = {}
    for name, rows in tables.items():
        path = source / name
        with path.open('w', newline='') as stream:
            csv.writer(stream, quotechar="'").writerows(rows)
        checksums[name] = hashlib.md5(path.read_bytes()).hexdigest()
    monkeypatch.setattr(generator, 'CHECKSUMS', checksums)
    output = tmp_path / 'output'
    manifest = generator.make(source, output, 20)
    assert manifest['svg_validation_notices'] == 0
    data = (output / 'europe-pypsa-v0.7.svg').read_bytes()
    equipment = [g for g in ET.fromstring(data).iter() if 'data-code' in g.attrib]
    assert {g.get('data-voltage') for g in equipment} == {'220', '380'}
    assert {g.get('data-source-voltage') for g in equipment} == {'225', '400'}
    assert {g.get('data-source-id') for g in equipment} >= {'bus-400', 'bus-225'}
    workspace = Workspace(tmp_path / 'workspace')
    validation = ImportValidation(workspace)
    checked = validation.check('map', data, 'europe-pypsa-v0.7.svg')
    assert checked['valid'] and checked['issues'] == []
    validation.apply(checked['id'])
    checked = validation.check('plan', (output / 'europe-synthetic-plan.xlsx').read_bytes(), 'europe-synthetic-plan.xlsx')
    assert checked['valid'] and checked['issues'] == []
    validation.apply(checked['id'])
    assert len(workspace.plan.measures) == 20
