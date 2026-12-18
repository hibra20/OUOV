# European network performance baseline

The large public-grid fixture exposes a renderer bottleneck. Continuous hover usually fits within one frame;
panning and wheel zoom repaint the complex SVG too slowly for smooth interaction. API scene calculation is much
faster than this rendering work. The baseline uses the production frontend from revision `91b97db`.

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
| Generated SVG / Excel | 26.84 MiB / 2.70 MiB |

Selectable groups comprise 9,201 circuits, 9,201 sections, 6,863 stations, 6,863 busbars and 945 transformer/converter
symbols. These are display/model groups, not 33,073 distinct physical assets. Connection vertices are retained
without simplification, projected into an equirectangular overview and rounded to 0.01 map units. Transformer and
converter geometries become symbols. Station labels are added for interaction testing.

The plan contains 4,500 FS, 250 ABN and 250 IBN measures spread across 2027. All dates, project assignments, reasons
and responsibilities are synthetic. This is not an ENTSO-E operational model, a switching state or a load-flow case.
Source voltage values are retained; OUOV currently places non-220 kV values in its 380 kV visibility category.
Leave all voltage levels enabled when testing the complete fixture.

![European public-grid fixture in the production planning view](screenshots/17-performance-europe.jpg)

## Environment and method

- Apple M5, 10 logical CPUs, 24 GiB RAM; macOS 27.2.1 arm64.
- Python 3.14.5; Chrome 158.0.0.0, Metal renderer on the M5.
- Browser surface 1600 × 1000 pixels at 75% browser zoom: the measured CSS viewport is 2133 × 1333 with DPR 0.75.
  The map canvas is approximately 1452 × 766 CSS pixels. Every recorded phase includes its actual viewport.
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

| Phase | Median frame interval | p95 | Long tasks ≥50 ms |
|---|---:|---:|---:|
| Idle, full network | 8.3 ms | 8.4 ms | 0 |
| Hover, full network | 8.3 ms | 9.2 ms | 0 |
| Pan, full network | 83.3 ms | 100.0 ms | 119 |
| Wheel zoom, full network | 83.3 ms | 100.0 ms | 120 |
| Pan, regional view | 58.4 ms | 91.6 ms | 119 |
| Hover, regional view | 8.3 ms | 9.4 ms | 1 |

All continuous phases record **zero React commits and zero application auxiliary hit queries**. The regional hover
phase includes three frame intervals over 16.7 ms and one 57 ms long task; it is not completely free of outliers.
A settled hover shows a valid equipment tooltip after **161 ms**, including the intended 150 ms delay.
One congested regional click produces **16 choices**, makes **17 stack queries taking 86 ms in total**, and reaches
two animation frames after **108 ms**. Click picking is another cost to watch in dense regions.

Controlled pan probes keep the same viewport, date range and underlying network:

| Visible content | Median | p95 |
|---|---:|---:|
| Names, overview and normal measure overlays | 83.3 ms | 100.0 ms |
| Names hidden | 58.3 ms | 66.7 ms |
| Names and overview hidden | 25.0 ms | 25.9 ms |
| Names and overview hidden; all highlight-kind switches off | 25.0 ms | 25.1 ms |

The final row still contains 229 grey state-overlay paths; switching off the highlight kinds does not remove all
state information. Normal measure overlays contain 658 paths. These counts describe paths, not equipment.
The probes identify substantial drawing costs from names and from the vector overview. They do not prove which
internal browser paint or raster stage consumes each millisecond. No renderer optimization is included in this baseline.

Opening the planning view from an already downloaded workspace mounts the map DOM in **704 ms** and reaches two
animation frames in **878 ms**. A separate **419 ms** long task occurs while the vector overview loads, after those
two frames; they do not mean the whole view is fully interactive. The mounted SVG contains roughly 73,000 nodes.
The preparation screen becomes available in **878 ms** on the measured reload. These are individual samples,
not cold end-to-end startup percentiles. Browser resource timing records the map JSON at **412 ms**, with
**9.71 MiB compressed / 41.31 MiB decoded** over loopback.

The reported JS heap is about 64 MiB after the probes, with transient samples up to about 140 MiB around opening.
This excludes native DOM/SVG, GPU and other browser allocations. It is not total browser memory.

## Backend results

| Operation | Median | p95 | p99 |
|---|---:|---:|---:|
| January scene, 429 active measures | 33.9 ms | 71.1 ms | 73.3 ms |
| Whole-plan scene, 5,000 active measures | 68.6 ms | 109.7 ms | 111.1 ms |
| June network-state scene, 557 active measures | 39.6 ms | 76.2 ms | 77.3 ms |
| January scene, ten concurrent requests | 416.5 ms | 508.2 ms | 603.5 ms |

Single import measurements: SVG validation **2.29 s**, apply **1.28 s**; Excel validation **5.22 s**, apply **5.23 s**.
Validation and apply are distinct operations. Full-plan notices take **57.3 ms** cold and **1.2 ms** cached. Map JSON
serialization/response takes **425 ms** in-process and contains 41.31 MiB uncompressed. The backend benchmark's
cumulative process peak RSS is **624 MiB**, including import and all probes; it excludes the browser. The app is
designed for one local user; the ten-worker result measures contention rather than a multi-user service capacity.

Raw measurements:
[backend](../.ecc/benchmarks/europe-v0.7-backend.json) ·
[browser](../.ecc/benchmarks/europe-v0.7-browser.json).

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
ignored by Git. The generator needs internet access only when `--download` retrieves a missing source file.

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

## Next optimization experiments

1. Rasterize the overview once per loaded map, retaining its viewport rectangle and navigation controls. Re-run the
   same pan and zoom probes to verify that the overview no longer adds a large paint cost.
2. Reduce label drawing during gestures and at distant zoom levels, while preserving names in hover, search and
   exports. Measure before/after with identical geometry and viewport.
3. If p95 remains above the 16.7 ms target, prototype a composited gesture preview and commit the exact SVG viewport
   after the gesture. Verify picking alignment and export coordinates after each gesture.
4. Profile large-map import and map JSON duplication separately. Measure retained memory as well as time before
   adding caches; current browser heap figures do not capture native SVG/GPU allocations.

The target for navigation is p95 below 16.7 ms on the same baseline hardware. The current renderer does not meet it.
