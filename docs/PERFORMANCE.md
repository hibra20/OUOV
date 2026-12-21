# European network performance

The December 21 comparison covers the first input, pauses between wheel steps, and the final exact redraw.
The baseline is the existing composited production frontend at the start of this change (Vite bundle
`index-B68wxG_B.js`). Earlier results for the transition from per-frame SVG redraws to compositing appear below.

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

![Same viewport with both name categories disabled](screenshots/18-map-labels-hidden.jpg)

## December 21 navigation comparison

Each cell shows **before → after**. Frame intervals and task durations are in milliseconds.

| Input | p50 | p95 | p99 | Maximum | Long Tasks | Longest task |
|---|---:|---:|---:|---:|---:|---:|
| Continuous fine wheel deltas | 16.7 → 16.7 | 16.8 → 16.8 | 150.0 → 33.3 | 183.3 → 150.0 | 2 → 1 | 185 → 162 |
| Spaced wheel steps | 16.7 → 16.7 | 166.6 → 16.8 | 183.4 → 66.7 | 183.4 → 150.0 | 16 → 2 | 192 → 153 |
| Spaced wheel with pointer moves | 16.7 → 16.7 | 133.4 → 16.8 | 150.1 → 66.5 | 166.6 → 116.7 | 9 → 2 | 182 → 130 |
| Alternating zoom buttons | 16.7 → 16.7 | 100.0 → 16.8 | 116.7 → 49.9 | 150.0 → 133.4 | 8 → 2 | 158 → 147 |
| Continuous drag | 16.7 → 16.7 | 16.8 → 16.8 | 149.9 → 66.7 | 166.6 → 133.3 | 2 → 2 | 173 → 147 |
| CDP wheel with mouse moves | 16.7 → 16.7 | 166.7 → 16.8 | 183.3 → 66.7 | 200.1 → 150.0 | 21 → 2 | 200 → 155 |
| CDP four clicks in, four out | 16.7 → 16.7 | 66.6 → 16.8 | 100.1 → 50.0 | 116.7 → 166.7 | 8 → 2 | 85 → 179 |
| CDP drag with capture | 16.7 → 16.7 | 16.8 → 16.8 | 183.4 → 50.0 | 183.4 → 133.3 | 5 → 2 | 187 → 146 |

Both production builds used the packaged Europa example pair in a separate workspace. The full import validator
returned zero errors and zero notices for each file. The January 1–30 Measures view had 429 active measures,
658 highlight paths, both name categories enabled, all voltages visible, the overview open and project colours off.
Each phase began at the same full-network viewBox. Chrome 158 ran headless on an Apple M5 with Metal, a 1920 × 1200
CSS viewport, DPR 1 and a 1238 × 628 map. There was no throttling.

The DOM probes sent 90 successive small wheel deltas or drag positions, or eight individual inputs separated by
240 ms. The mixed probe sent a pointer move one frame after each wheel event. The separate Chrome DevTools
Protocol (CDP) probes used browser hit testing and real pointer capture. They sent eight wheel-and-move pairs with
240 ms pauses, four zoom-in followed by four zoom-out clicks with 160 ms pauses, or a 100 × 50 pixel drag in
50 steps. CDP waits for input dispatch before the next pause. A physical mouse or trackpad was not instrumented.

Each phase sampled rAF from immediately before input through at least 1.1 seconds after the last input, including
the idle commit. Long Tasks are browser main-thread entries of at least 50 ms. Percentiles span the whole window,
including quiet frames. Each cell represents one run on this machine. Refresh scheduling, display presentation
and physical input latency are different measurements.

The eight spaced wheel inputs started eight previews and wrote the SVG viewBox 16 times in the baseline. The
updated build started one preview and wrote the viewBox once. All recorded navigation phases had zero React
commits. With Chrome-routed wheel and mouse movement, p95 fell from 166.7 to 16.8 ms and the Long Task count
from 21 to 2. The remaining two tasks lasted 75 ms near the first input and 155 ms at the idle redraw.

The button sequence shows the trade-off at the boundary. Eight browser-routed clicks produced two Long Tasks,
down from eight, while the maximum frame interval increased from 116.7 to 166.7 ms. The longest task lasted
179 ms at settle. In the native drag, p99 fell from 183.4 to 50.0 ms. Initial DOM mounting took 1.35 s before
and 1.61 s after in the corresponding DOM-probe runs. Label classification now occurs at mount. Individual load
samples cannot isolate its contribution.

The zoom anchor differed by less than 0.001 CSS pixels both during preview and after the exact commit.
The browser checked hidden SVG text during a
wheel pause and a held overview drag, the two panel switches, stored preferences, full station hover text and
equipment selection after zoom. It verified that the same highlight path stayed mounted across a manual label
change. Regression tests cover both label categories in vector exports, preview coordinates, rebasing and external
viewport restoration. PNG export consumes the same standalone SVG.

Raw runs include input-release offsets, per-task start times and durations, viewport configuration and build
resources. [DOM baseline](../.ecc/benchmarks/europe-navigation-before.json) ·
[CDP baseline](../.ecc/benchmarks/europe-navigation-native-before.json) ·
[updated build and functional checks](../.ecc/benchmarks/europe-navigation-after.json).

## Presented frames, zoomed in and at DPR 2

rAF intervals and Long Tasks describe the main thread only. This comparison counts the frames Chrome reports as
presented (`PipelineReporter` in a trace) and adds a view of one fifth of the network, where people work. Before is
release 0.3.10. Input went through the Chrome DevTools Protocol; Chrome 158 headless, Apple M5, viewport 1600 × 1000,
DPR 2, 658 highlight paths, names on. Before is one run; after shows the slowest task of two to four runs.

| Input | Presented frames before → after | Longest main-thread task before → after |
|---|---:|---:|
| Separate wheel steps | 9 → 9 | 153 → 51 ms |
| Trackpad zoom, full network | 97 → 95 | 143 → 74 ms |
| Drag, full network | 151 → 134–173 | 147 → 78 ms |
| Trackpad zoom, zoomed in | 93 → 94 | 138 → 55 ms |
| Drag, zoomed in | 119 → 120 | 137 → below 50 ms |
| Zoom buttons | 11 → 11 | 155 → 52 ms |

A discarded attempt with a second, name-free copy of the SVG presented 14 instead of 93 frames for the same zoomed-in
trackpad gesture: Chrome recomputed the layers of the whole map for every frame (`Layerize`, about 210 ms each).
The rAF probes at the full view did not show this.

## Earlier compositing benchmark

### Environment and method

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

### Earlier browser results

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

All navigation shares a 700 ms idle period. Dragging holds the preview through release. Imported name text and
label drawing groups are classified once at mount. During movement they use `display: none`. The switch is an
attribute on each name (`map/names.ts`), not a selector on a common ancestor, which would restyle the whole tree.
At rest the exact view is painted first. The names inside it follow in steps of 2,000 elements, interrupted by any
new movement; names outside the view stay out of layout and paint. Names whose place cannot be read from plain
coordinates (outlined or transformed ones) are always restored. The two stored visibility flags decide which
categories return. The toolbar updates these same flags. Updating them
preserves the scene geometry, highlight paths, equipment filters and selection.

Maps with at least 2,000 selectable groups or 500,000 SVG characters keep a composited surface with a 25% margin
on every side. The SVG stays the size of the map canvas and can paint into the margin. Starting a gesture within
that margin needs no viewBox write. Motion transforms the surface and rebases before exposing an empty edge.
The logical viewport stays available to the overview and saved views. On idle the renderer commits the exact box
and restores the enabled labels. The original drawing and manual visibility determine vector and raster exports.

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

For the December 21 phases, start with the preparation view and call `gridBenchmark.open()`, select **Measures**,
then use the following in the page context. Each run starts with both name categories enabled.

```js
for (const mode of ['zoom', 'wheel_steps', 'wheel_mouse', 'buttons', 'pan']) {
  gridBenchmark.full();
  await new Promise(resolve => setTimeout(resolve, 850));
  await gridBenchmark.navigation(mode);
}
```

With a CDP session attached to the same page, call `nativeNavigation(send)` from
`tools/browser_grid_input.mjs`, where `send(method, params)` sends a command to that page and returns its result.
For the updated frontend, call `gridBenchmark.verifyNavigation()` in the page, then save `gridBenchmark.collect()`.
The functional probe exercises the switches and ends with both name categories enabled.

Record actual viewport, browser zoom, selected range, highlight switches and overview visibility with the result.
For the isolation probes, change only the named controls and allow the new scene to finish loading. Restore names,
overview and FS/ABN/IBN highlighting afterwards; keep project highlighting off. Manual interaction while a probe is
running can invalidate it.

## Remaining work

The exact repaint and each step of names still take about 40–55 ms on the European fixture. Initial SVG
mounting, overview generation, dense click picking and large overscan rebases also do work proportional to the
drawing. The older load and click probes above quantify separate costs. Further comparisons should retain the
same input sequences, physical canvas dimensions and post-release sampling window.
