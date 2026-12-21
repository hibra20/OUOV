#!/usr/bin/env python3
"""Measure local import and API latency for a generated public-grid fixture."""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import resource
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from fastapi.testclient import TestClient
from outage_visualisation.api import create_app
from outage_visualisation.import_validation import ImportValidation
from outage_visualisation.workspace import Workspace

HEADERS = {'X-Outage-Visualisation-Client': 'benchmark'}


def summary(values):
    ordered = sorted(values)
    return {'samples': len(values), 'p50_ms': round(statistics.median(ordered), 3),
            'p95_ms': round(ordered[max(0, math.ceil(len(ordered)*.95)-1)], 3),
            'p99_ms': round(ordered[max(0, math.ceil(len(ordered)*.99)-1)], 3),
            'min_ms': round(ordered[0], 3), 'max_ms': round(ordered[-1], 3)}


def run(fixture: Path, folder: Path, destination: Path, samples: int):
    workspace = Workspace(folder)
    validator = ImportValidation(workspace)
    metrics = {}
    for kind, filename in [('map', 'europe-pypsa-v0.7.svg'), ('plan', 'europe-synthetic-plan.xlsx')]:
        started = time.perf_counter()
        result = validator.check(kind, (fixture / filename).read_bytes(), filename)
        metrics[f'{kind}_validation_ms'] = round((time.perf_counter()-started)*1000, 3)
        if not result['valid']:
            raise RuntimeError(result['issues'][:3])
        started = time.perf_counter()
        validator.apply(result['id'])
        metrics[f'{kind}_apply_ms'] = round((time.perf_counter()-started)*1000, 3)
        print(f'{kind}: validated and applied', flush=True)
    client = TestClient(create_app(workspace), base_url='http://127.0.0.1')
    views = {
        'month': {'start': '2027-01-01', 'end': '2027-01-30'},
        'all': {},
        'network_state': {'start': '2027-06-01', 'end': '2027-06-30', 'mode': 'netzstand'},
    }
    for label, view in views.items():
        values = []
        for i in range(samples):
            started = time.perf_counter()
            response = client.post('/api/scene', json=view, headers=HEADERS)
            values.append((time.perf_counter()-started)*1000)
            if response.status_code != 200:
                raise RuntimeError(response.text[:300])
            if i == 0:
                scene = response.json()
                metrics[f'{label}_scene_size'] = {'bytes': len(response.content), 'active_measures': len(scene['active']),
                                                'highlighted_equipment': len(scene['highlights']), 'notices': len(scene['hints'])}
        metrics[f'scene_{label}'] = summary(values)
        print(f'{label}: {metrics[f"scene_{label}"]}', flush=True)
    def request(_):
        started = time.perf_counter()
        r = client.post('/api/scene', json=views['month'], headers=HEADERS)
        if r.status_code != 200:
            raise RuntimeError(r.status_code)
        return (time.perf_counter()-started)*1000
    with ThreadPoolExecutor(max_workers=10) as pool:
        metrics['scene_month_concurrency_10'] = summary(list(pool.map(request, range(samples))))
    for label in ('cold', 'cached'):
        started = time.perf_counter()
        r = client.get('/api/plan/notices')
        if r.status_code != 200:
            raise RuntimeError(r.text[:300])
        metrics[f'full_plan_notices_{label}_ms'] = round((time.perf_counter()-started)*1000, 3)
    started = time.perf_counter()
    response = client.get('/api/map')
    if response.status_code != 200:
        raise RuntimeError(response.text[:300])
    metrics['map_payload_ms'] = round((time.perf_counter()-started)*1000, 3)
    metrics['map_payload_bytes'] = len(response.content)
    report = {'dataset': 'PyPSA-Eur v0.7', 'synthetic_measures': len(workspace.plan.measures),
              'equipment': len(workspace.index.elements), 'environment': {'platform': platform.platform(), 'python': platform.python_version(),
              'logical_cpus': os.cpu_count()}, 'method': 'FastAPI TestClient; production parsing, scene, validation and serialization; no TCP/network transfer; 100 samples by default; 10 concurrent monthly requests.',
              'metrics': metrics, 'process_peak_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == 'darwin' else 1024)}
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture', type=Path, default=ROOT / 'data/exports/performance-europe')
    parser.add_argument('--workspace', type=Path, default=ROOT / 'data/processed/performance-workspace')
    parser.add_argument('--output', type=Path, default=ROOT / '.ecc/benchmarks/europe-v0.7-backend-current.json')
    parser.add_argument('--samples', type=int, default=100)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error('--samples must be positive')
    run(args.fixture, args.workspace, args.output, args.samples)
