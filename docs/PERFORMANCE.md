# European network performance

Composited gestures reduce the median pan/zoom frame interval from **125 ms to 8.3 ms** in the paired local test.
The cached bitmap overview no longer replays the complete SVG on every viewport update. Exact SVG redraws at
gesture boundaries, initial map loading and dense click picking remain expensive.

The paired test uses the same corrected SVG and plan for the unmodified frontend from `5831127` and the optimized
frontend. The earlier December 18 baseline used a different SVG structure and is retained separately.

## Dataset and conversion

The pinned source is [PyPSA-Eur v0.7](https://zenodo.org/records/18619025), by Xiong, Fioriti, Neumann, Riepin and Brown.
Network data is OpenStreetMap-derived, © OpenStreetMap contributors, licensed under
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The conversion retains source IDs and attribution.

| Source content | Count |
|---|---:|
| Countries | 36 |
| Buses | 6,863 |
| AC lines | 9,162 |
| DC links | 39 |
| Transformers | 878 |
| Converters | 67 |
| Connections in total | 10,146 |
| Source connection geometry points | 808,922 |
| Selectable OUOV display groups | 33,073 |
| Synthetic planning measures / projects | 5,000 / 50 |
| Generated SVG / Excel | 28.59 MiB / 2.71 MiB |

Selectable groups comprise 9,201 circuits, 9,201 sections, 6,863 stations, 6,863 busbars and 945 transformer/converter
symbols. These are display/model groups, not 33,073 distinct physical assets. Connection vertices are retained
without simplification, projected into an equirectangular overview and rounded to 0.01 map units. Transformer and
converter geometries become symbols. Station labels are added for interaction testing.

The plan contains 4,500 FS, 250 ABN and 250 IBN measures spread across 2027. All dates, project assignments, reasons
and responsibilities are synthetic. This is not an ENTSO-E operational model, a switching state or a load-flow case.
The schema's display families use 220 for nominal voltages up to 225 kV and 380 for higher values. Original nominal
values are retained in `data-source-voltage` and station names. Leave all voltage levels enabled when testing the
complete fixture. This mapping serves the drawing schema; it does not change the source network's nominal voltages.

The converter checks the complete SVG structure, not just whether it can be parsed. The current SVG and matching
Excel plan pass the import validator with **zero errors and zero notices** in an empty workspace. The initial
conversion produced 31,144 notices from nonconforming sublayers and voltage fields; those defects are corrected.
If the fictional demo plan is loaded, its 13 missing-equipment errors are expected: choose **Close plan** before
loading this map, then import the matching synthetic plan. Existing plans are not silently discarded.

![European public-grid fixture in the production planning view](screenshots/17-performance-europe.jpg)

## Environment and method

- Apple M5, 10 logical CPUs, 24 GiB RAM; macOS 27.2.1 arm64.
- Python 3.14.5; Chrome 158.0.0.0, Metal renderer on the M5.
- Emulated CSS viewport 2133 × 1333, DPR 0.75, map canvas 1453 × 761 CSS pixels. The paired measurements use identical
  viewport, map viewBox, canvas dimensions, range and highlight switches; both wait for the overview to decode.
- Production frontend, reduced motion, no CPU or network throttling. Local authenticated server, separate benchmark
  workspace. The regular working files are not used by the benchmark.
- Browser baseline: **Measures**, 01.01.2027–30.01.2027, 429 active measures, all voltage levels and names enabled,
  overview visible, project highlights **off**. Decommissioning/commissioning state overlays remain visible.
- Each continuous phase samples 120 `requestAnimationFrame` intervals. Hover sends five pointer events per sampled
  frame along a real circuit. Drag and wheel events enter the normal application handlers; pointer capture alone
  is disabled during synthetic drags. A regional probe zooms five times into a German connection.
- Input is synthetic. Frame intervals measure main-thread scheduling, not guaranteed displayed FPS or official INP.
  Target lookup performed by the harness is excluded from auxiliary hit-query counters. React commits are counted
  through an initialization hook. Each final phase is one run; this is a local baseline, not a cross-device claim.
- Backend timings use FastAPI TestClient with production parsing and API serialization. Each scene has 100 samples;
  the concurrent probe sends 100 requests through ten workers. These timings exclude TCP and browser rendering.

## Browser results

| Phase | Before median | After median | Before p95 | After p95 |
|---|---:|---:|---:|---:|
| Pan, full network | 125.0 ms | 8.3 ms | 183.3 ms | 16.6 ms |
| Wheel zoom, full network | 125.0 ms | 8.3 ms | 191.7 ms | 9.4 ms |

The median interval is approximately 15 times shorter in this run. After optimization, regional pan measures
8.3 ms median / 9.3 ms p95; full-network hover measures 8.3 / 9.4 ms; regional hover measures 8.3 / 9.2 ms.
All recorded continuous phases have **zero React commits and zero application auxiliary hit queries**.

The long-task count falls from 119 to 4 for full-network pan, and from 121 to 3 for zoom. Expensive SVG redraws
remain at gesture boundaries: the pan phase includes a 289 ms long task and a 159 ms maximum sampled frame interval;
regional pan includes a 334 ms long task. Long-task accounting also covers release/settling after the sampled
frames. Hover has occasional outliers too. These results do not imply every input is handled within 16.7 ms.

A settled hover shows a valid tooltip after **163.5 ms**, including the intended 150 ms delay. A congested regional
click produces **19 choices**, makes **17 stack queries taking 156.5 ms**, and reaches two animation frames after
**259.4 ms**. Dense click picking remains a separate optimization opportunity.

The browser geometry check measures less than 0.001 pixel pan/release alignment error and **0.031 pixel** error at
the wheel-zoom anchor. A 1000 × 500 pixel drag triggers overscan rebasing and keeps the canvas covered. The gesture
preview clears afterwards and all **33,073** selectable groups remain. Unit tests also cover logical viewport reads,
zoom limits, external navigation, cancellation, exports and selecting after a large-map gesture.

Opening the already downloaded map mounts its DOM in **1.44 s**, reaches two frames in **1.80 s**, and finishes
decoding the overview around **3.03 s**. The mounted SVG contains 79,949 nodes. Overview generation includes a
1.12 s long task; mounting is not the same as full interactivity. The preparation screen appears after 1.72 s.
These are individual local samples, not startup percentiles. Map resource timing records **834 ms** over loopback,
with **9.77 MiB compressed / 43.38 MiB decoded**. Browser heap after the probes is about 65 MiB; native DOM/SVG,
GPU and other browser allocations are excluded.

## Rendering strategy

Maps with at least 2,000 selectable groups or 500,000 SVG characters use an HTML surface for gesture previews.
It draws a bounded 25% margin on each side, then applies CSS translation/scaling instead of rewriting the SVG
viewBox on every frame. Before movement can expose an empty edge, it rebases. Names are hidden during movement
and return when the exact SVG viewport is committed on release or after 160 ms of inactivity. Saved views read
the logical viewport during a preview. Selection and exports retain the original vector geometry.

The overview caches a bitmap with a maximum dimension of 512 pixels per loaded map; this fixture produces
470 × 512 pixels. Showing the overview again reuses it. Object URLs are released when no longer needed. Browsers
without the required decoding/canvas support retain a vector-image fallback. Arrow keys, Home and overview dragging
continue to navigate the map; overview dragging shares the composited preview.

## Backend results

| Operation | Median | p95 | p99 |
|---|---:|---:|---:|
| January scene, 429 active measures | 87.0 ms | 170.2 ms | 200.9 ms |
| Whole-plan scene, 5,000 active measures | 187.9 ms | 268.9 ms | 291.2 ms |
| June network-state scene, 557 active measures | 102.9 ms | 188.9 ms | 197.4 ms |
| January scene, ten concurrent requests | 1024.9 ms | 1252.3 ms | 1296.8 ms |

Single import measurements: SVG validation **7.30 s**, apply **5.14 s**; Excel validation **11.05 s**, apply **10.98 s**.
Validation and apply are distinct operations; the benchmark map check also revalidates the previously stored plan.
Full-plan notices take **142.4 ms** cold and **2.7 ms** cached. These are planning notices, distinct from SVG import
diagnostics. Map JSON serialization/response takes **819 ms** in-process and contains 43.38 MiB uncompressed.
The benchmark's cumulative process peak RSS is **793 MiB**, including import and all probes; it excludes the browser. The app is
designed for one local user; the ten-worker result measures contention rather than a multi-user service capacity.

Raw measurements:
[current backend](../.ecc/benchmarks/europe-v0.7-backend-current.json) ·
[paired browser before](../.ecc/benchmarks/europe-v0.7-browser-before.json) ·
[paired browser after](../.ecc/benchmarks/europe-v0.7-browser-after.json).
The [December 18 browser](../.ecc/benchmarks/europe-v0.7-browser.json) and
[backend](../.ecc/benchmarks/europe-v0.7-backend.json) reports are historical. The corrected file has additional
schema sublayers and display-voltage normalization; do not treat cross-date backend timing differences as an
effect of the frontend optimization.

## Reproduce

Use the development setup in the [README](../README.md#developing-and-checking), including the built frontend.
From the repository root:

```sh
# Downloads five pinned public CSV files; checks their published MD5 values.
.venv/bin/python tools/prepare_performance_grid.py --download

# Validates and applies files in a separate workspace; measures scene and import costs.
.venv/bin/python tools/benchmark_backend.py

# Serves that workspace using this checkout's backend and production frontend.
PYTHONPATH=backend .venv/bin/python -m outage_visualisation \
  --workspace data/processed/performance-workspace --port 8138 --no-browser
```

Generated files live under `data/exports/performance-europe/`:
`europe-pypsa-v0.7.svg`, `europe-synthetic-plan.xlsx` and `manifest.json`. The manifest includes per-source checksums,
counts, byte sizes and conversion limitations. Raw downloads, generated files and the benchmark workspace are
ignored by Git. The ready-to-load public pair and manifest are also included under
[example networks](<../example networks/README.md>). To regenerate that copy, pass `--output 'example networks'`.
The generator needs internet access only when `--download` retrieves a missing source file.

For browser probes, use an isolated Chrome context. Inject `tools/browser_grid_boot.js` before application scripts
on navigation, then execute the async function in `tools/browser_grid_benchmark.js` in the page context. Both scripts
can be supplied to a browser automation driver; in DevTools, wrap the async function in parentheses and invoke it.
Open the one-time address printed by the server, wait for the preparation overview, and run:

```js
await gridBenchmark.open();
// Select Measures in the interface if a previous local preference restored Network state.
await gridBenchmark.run('global_idle', 'idle', 120);
await gridBenchmark.run('global_hover', 'hover', 120, 5);
await gridBenchmark.run('global_pan', 'pan', 120);
await gridBenchmark.run('global_zoom', 'zoom', 120);
gridBenchmark.regional();
// Allow the viewport change to settle before starting another probe.
await gridBenchmark.run('regional_pan', 'pan', 120);
await gridBenchmark.run('regional_hover', 'hover', 120, 5);
await gridBenchmark.settle();
await gridBenchmark.pick();
JSON.stringify(gridBenchmark.collect(), null, 2);
gridBenchmark.destroy();
```

Record actual viewport, browser zoom, selected range, highlight switches and overview visibility with the result.
For the isolation probes, change only the named controls and allow the new scene to finish loading. Restore names,
overview and FS/ABN/IBN highlighting afterwards; keep project highlighting off. Manual interaction while a probe is
running can invalidate it.

## Remaining work

Continuous pan/zoom meet the 16.7 ms p95 target in this local run. Redraws at gesture boundaries, initial SVG parsing,
overview generation and dense click picking remain the largest visible costs. Future work should profile those
separately, along with map JSON duplication and native SVG/GPU memory, and repeat the same paired measurements
before accepting another optimization. There is no cross-device or arbitrary-network frame-rate guarantee.
