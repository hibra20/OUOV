#!/usr/bin/env python3
"""Convert the pinned PyPSA-Eur v0.7 public network into a local OUOV performance fixture.

The network is OSM-derived data under ODbL 1.0. Outage dates and project assignments
are deterministic test data, not reports about the real network.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
SOURCE = 'https://zenodo.org/records/18619025'
CHECKSUMS = {
    'buses.csv': '031c30f04dc24e99210b3f5ad8a01c94',
    'lines.csv': '04d1e7cb33835de9c7d8be4716c6a8bf',
    'links.csv': '2ddd515a30cfc19205e6681def579fbd',
    'transformers.csv': 'b6730b52097d2691d49231bdd53c7bd4',
    'converters.csv': 'fe13a4f336fdc273c808cdfc485b4753',
}
NS = 'http://www.w3.org/2000/svg'
NUMBER = re.compile(r'[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?')


def rows(path: Path) -> list[dict]:
    # These exports use single quotes around WKT fields containing commas.
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream, quotechar="'"))


def project(lon: float, lat: float) -> tuple[float, float]:
    """Equirectangular overview, with longitude scaled at 50 degrees north."""
    return (lon + 15) * 160 * math.cos(math.radians(50)), (74 - lat) * 160


def coordinates(wkt: str) -> list[tuple[float, float]]:
    if not wkt.startswith(('LINESTRING (', 'POINT (')):
        raise ValueError(f'Unsupported source geometry: {wkt[:50]}')
    values = [float(v) for v in NUMBER.findall(wkt.partition('(')[2])]
    if len(values) % 2:
        raise ValueError('A source geometry has an incomplete coordinate pair.')
    return [project(values[i], values[i + 1]) for i in range(0, len(values), 2)]


def identifier(kind: str, source: str) -> str:
    return '_' + str(uuid5(NAMESPACE_URL, f'pypsa-eur:0.7:{kind}:{source}'))


def display_voltage(voltage: int) -> int:
    """The SVG planning schema has two display families; preserve nominal values separately."""
    return 220 if voltage <= 225 else 380


def group(container: ET.Element, kind: str, source: str, name: str, voltage: int, **extra) -> ET.Element:
    attrs = {'id': identifier(kind, source), 'data-uuid': identifier(kind, source)[1:],
             'data-type': kind, 'data-code': f'{kind}-{source}', 'data-name': name,
             'data-voltage': str(display_voltage(voltage)), 'data-source-voltage': str(voltage), 'data-source-id': source}
    attrs.update({f'data-{k.replace("_", "-")}': str(v) for k, v in extra.items()})
    return ET.SubElement(container, 'g', attrs)


def make(source: Path, output: Path, measures: int, download: bool = False) -> dict:
    started = time.perf_counter()
    source.mkdir(parents=True, exist_ok=True)
    source_files = {}
    for name, md5 in CHECKSUMS.items():
        path = source / name
        if not path.exists():
            if not download:
                raise FileNotFoundError(f'{path}: use --download to retrieve the pinned public dataset.')
            urllib.request.urlretrieve(f'{SOURCE}/files/{name}', path)
        data = path.read_bytes()
        if hashlib.md5(data).hexdigest() != md5:
            raise ValueError(f'{name} differs from the published v0.7 checksum.')
        source_files[name] = {'bytes': len(data), 'md5': md5, 'sha256': hashlib.sha256(data).hexdigest()}
    buses = rows(source / 'buses.csv')
    stations = {r['bus_id']: r for r in buses}
    if len(stations) != len(buses):
        raise ValueError('Duplicate source bus identifiers.')
    locations = {key: project(float(r['x']), float(r['y'])) for key, r in stations.items()}
    xmin, xmax = min(x for x, _ in locations.values()) - 100, max(x for x, _ in locations.values()) + 100
    ymin, ymax = min(y for _, y in locations.values()) - 100, max(y for _, y in locations.values()) + 160
    root = ET.Element('svg', {'xmlns': NS, 'viewBox': f'{xmin:.2f} {ymin:.2f} {xmax-xmin:.2f} {ymax-ymin:.2f}',
                             'data-schema': 'gridplanner-svg/1', 'data-revision': 'pypsa-eur-0.7', 'data-line-width': '3'})
    ET.SubElement(root, 'title').text = 'European high-voltage network · PyPSA-Eur v0.7 · performance fixture'
    ET.SubElement(root, 'desc').text = ('Source: Xiong, Fioriti, Neumann, Riepin, Brown, PyPSA-Eur v0.7; '
        f'{SOURCE}; © OpenStreetMap contributors; ODbL 1.0. Geographic display conversion for performance testing. '
        'Nominal voltages retained in data-source-voltage; data-voltage uses 220/380 display families. '
        'Added busbars and sections are display/model groups. Outage plan is synthetic.')
    ET.SubElement(root, 'rect', {'id': 'background', 'x': f'{xmin:.2f}', 'y': f'{ymin:.2f}',
        'width': f'{xmax-xmin:.2f}', 'height': f'{ymax-ymin:.2f}', 'fill': '#FFFFFF'})
    ET.SubElement(root, 'g', {'id': 'highlights'})
    network = ET.SubElement(root, 'g', {'id': 'Network-Map-1-SVG'})
    layers = {name: ET.SubElement(network, 'g', {'id': name, 'data-name': name}) for name in
              ['Lines_52', 'Lines_110', 'Lines_220', 'Lines_380', 'Stations_52', 'Stations_110',
               'Stations_220', 'Stations_380', 'Station frames', 'Large equipment', 'Boundaries', 'Transformers', 'Legend', 'loose elements']}
    for key, bus in stations.items():
        voltage = int(float(bus['voltage']))
        x, y = locations[key]
        colour = '#008A45' if voltage in (220, 225) else '#D62027' if voltage >= 380 else '#7C3AED'
        name = f'{bus["country"]} · {key} · {voltage} kV'
        station = group(layers[f'Stations_{display_voltage(voltage)}'], 'UA', key, name, voltage,
                        operator=f'OSM country {bus["country"]}', source_dc=bus['dc'])
        symbol = ET.SubElement(station, 'g', {'data-name': 'substation-small', 'data-part': 'substation'})
        ET.SubElement(symbol, 'circle', {'cx': f'{x:.2f}', 'cy': f'{y:.2f}', 'r': '3', 'fill': '#FFFFFF', 'stroke': colour, 'stroke-width': '1.2'})
        bar = group(station, 'SS', key, name, voltage)
        ET.SubElement(bar, 'line', {'x1': f'{x-4:.2f}', 'y1': f'{y:.2f}', 'x2': f'{x+4:.2f}', 'y2': f'{y:.2f}', 'stroke': colour, 'stroke-width': '2'})
        label = ET.SubElement(symbol, 'g', {'data-name': 'label', 'data-part': 'label'})
        ET.SubElement(label, 'text', {'x': f'{x+5:.2f}', 'y': f'{y-4:.2f}', 'font-size': '7', 'fill': '#334155',
            'data-for': station.get('id')}).text = f'{bus["country"]} {key}'
    edge_counts, geometry_points = {}, 0
    for family, id_column in [('lines', 'line_id'), ('links', 'link_id'), ('transformers', 'transformer_id'), ('converters', 'converter_id')]:
        items = rows(source / f'{family}.csv')
        edge_counts[family] = len(items)
        for item in items:
            a, b = item['bus0'], item['bus1']
            if a not in stations or b not in stations:
                raise ValueError(f'{family}: a source connection has an unknown endpoint.')
            volt = int(float(item.get('voltage') or item.get('voltage_bus0') or stations[a]['voltage']))
            points = coordinates(item['geometry'])
            geometry_points += len(points)
            key = family + ':' + item[id_column]
            colour = '#008A45' if volt in (220, 225) else '#D62027' if volt >= 380 else '#7C3AED'
            if family in ('lines', 'links'):
                line = group(layers[f'Lines_{display_voltage(volt)}'], 'SK', key,
                             f'{item[id_column]} · {stations[a]["country"]}–{stations[b]["country"]} · {volt} kV', volt,
                             **{'from': 'SS-' + a, 'to': 'SS-' + b, 'operator': ';'.join(sorted({f'OSM country {stations[s]["country"]}' for s in (a, b)}))})
                section = group(line, 'SKZ', key, key, volt, circuit=line.get('id'),
                                **{'from': 'SS-' + a, 'to': 'SS-' + b,
                                   'conductor': 'cable' if item.get('underground') == 't' else 'overhead'})
                attrs = {'d': 'M' + ' L'.join(f'{x:.2f} {y:.2f}' for x, y in points), 'fill': 'none', 'stroke': colour,
                         'stroke-width': '1.4', 'data-name': f'.{display_voltage(volt)}kV', 'data-part': 'voltage'}
                if item.get('underground') == 't':
                    attrs['stroke-dasharray'] = '5 3'
                ET.SubElement(section, 'path', attrs)
            else:
                equipment = group(layers['Transformers'], 'TR', key, f'{family[:-1]} · {item[id_column]}', volt,
                                  parent=identifier('UA', a), **{'from': 'SS-' + a, 'to': 'SS-' + b})
                x, y = points[len(points)//2]
                ET.SubElement(equipment, 'circle', {'cx': f'{x-2:.2f}', 'cy': f'{y:.2f}', 'r': '3', 'fill': 'none', 'stroke': '#475569', 'stroke-width': '1'})
                ET.SubElement(equipment, 'circle', {'cx': f'{x+2:.2f}', 'cy': f'{y:.2f}', 'r': '3', 'fill': 'none', 'stroke': '#475569', 'stroke-width': '1'})
    ET.SubElement(layers['Legend'], 'text', {'x': f'{xmin+20:.2f}', 'y': f'{ymax-35:.2f}', 'font-size': '18', 'fill': '#334155'}).text = 'PyPSA-Eur v0.7 · © OpenStreetMap contributors · ODbL 1.0 · Synthetic outage plan · Not an operational grid model'
    output.mkdir(parents=True, exist_ok=True)
    svg_path = output / 'europe-pypsa-v0.7.svg'
    ET.ElementTree(root).write(svg_path, encoding='utf-8', xml_declaration=True)
    from outage_visualisation.svg_map import load_map
    from outage_visualisation.model import Measure, Project, Target, TIMEZONE
    from outage_visualisation.excel import write_workbook, read_plan
    parse_start = time.perf_counter()
    _, index = load_map(svg_path.read_bytes())
    parse_seconds = time.perf_counter() - parse_start
    from outage_visualisation.svg_structure import warnings
    map_issues = warnings(svg_path.read_bytes())
    if map_issues:
        raise ValueError(f'Fixture SVG validation messages ({len(map_issues)}): {map_issues[:3]}')
    circuits = [e for e in index.elements.values() if e.type == 'SK']
    base = datetime(2027, 1, 1, 7, tzinfo=TIMEZONE)
    projects = [Project(id=f'PERF-P{i:03}', name=f'Synthetic project {i}', color=['#7C3AED', '#0891B2', '#BE123C'][i%3],
                        start=base, end=base.replace(month=12, day=31), element_ids=[e.id for e in circuits[i::50]]) for i in range(50)]
    outages = []
    for i in range(measures):
        kind = 'ABN' if i % 20 == 18 else 'IBN' if i % 20 == 19 else 'FS'
        start = base + timedelta(days=(i * 17) % 350)
        outages.append(Measure(id=f'PERF-{kind}-{i:05}', type=kind, status='Confirmed', start=start,
                               end=start + timedelta(days=3+i%15) if kind == 'FS' else None,
                               project_id=projects[i%50].id, targets=[Target(element_id=circuits[(i*7919)%len(circuits)].id, row=i+2)],
                               reason='Synthetic performance fixture; no real outage', responsible='Performance example'))
    plan_path = output / 'europe-synthetic-plan.xlsx'
    plan_path.write_bytes(write_workbook(index, outages, projects))
    checked = read_plan(plan_path.read_bytes(), plan_path.name, index)
    if checked.issues:
        raise ValueError(f'Fixture import messages: {checked.issues[:3]}')
    summary = {'source': SOURCE, 'version': '0.7', 'license': 'ODbL-1.0', 'attribution': '© OpenStreetMap contributors; Xiong, Fioriti, Neumann, Riepin, Brown',
               'source_files': source_files, 'buses': len(buses), 'connections': edge_counts,
               'countries': sorted({r['country'] for r in buses}), 'geometry_points': geometry_points,
               'equipment': len(index.elements), 'types': dict(Counter(e.type for e in index.elements.values())),
               'measures': len(checked.measures), 'projects': len(checked.projects), 'svg_bytes': svg_path.stat().st_size,
               'svg_validation_notices': len(map_issues),
               'xlsx_bytes': plan_path.stat().st_size, 'map_parse_seconds': round(parse_seconds, 4),
               'generation_seconds': round(time.perf_counter()-started, 4),
               'limitations': ['Synthetic outage/project dates, not real network states.', 'UA/SS and SK/SKZ groups are separate selectable display objects, not extra physical assets.',
                              'data-voltage is a display family: nominal voltages up to 225 kV use 220, higher values use 380. Original nominal values remain in data-source-voltage. All voltage filters should be enabled for this fixture.',
                              'Equirectangular projection; coordinates rounded to 0.01 map units; no vertex simplification.']}
    (output / 'manifest.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k:v for k,v in summary.items() if k != 'source_files'}, indent=2), flush=True)
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'data/raw/pypsa-eur-v0.7')
    parser.add_argument('--output', type=Path, default=ROOT / 'data/exports/performance-europe')
    parser.add_argument('--measures', type=int, default=5000)
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    if args.measures < 1:
        parser.error('--measures must be positive')
    make(args.source, args.output, args.measures, args.download)
