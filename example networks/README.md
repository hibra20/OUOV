# European large-network example

**Choose Close plan first if the fictional demo plan or a different network's plan is loaded.**
Those equipment codes do not match this network. Closing a plan retains it in the history archive.

Load **europe-pypsa-v0.7.svg** with **Load map**, apply the validated map, then import
**europe-synthetic-plan.xlsx** to exercise planning, filtering and highlights.
Keep all voltage levels enabled. Project highlighting is disabled by default.

The drawing contains 6,863 buses, 10,146 connections and 33,073 selectable display groups.
Station/busbar and circuit/section pairs count as separate display objects. The 5,000 planning
measures and 50 projects are synthetic; their dates do not describe actual outages.

Network source: Xiong, Fioriti, Neumann, Riepin and Brown,
[PyPSA-Eur v0.7](https://zenodo.org/records/18619025).
© OpenStreetMap contributors. Network data and the converted SVG database are licensed under
[Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
This data license is separate from the application's code license.

The conversion uses an equirectangular projection and preserves line geometry without vertex
simplification, rounding coordinates to 0.01 map units. Added busbars and transformer/converter
symbols support the OUOV display model. Original source IDs remain in the drawing. This is a
performance example, not a validated operational or load-flow model. The schema's display
families use 220 for nominal voltages up to 225 kV and 380 for higher values. Original nominal
voltages remain in `data-source-voltage` and station names. Both the SVG and its matching plan
pass the complete import validation without errors or notices when no incompatible plan is loaded.

`manifest.json` records source checksums, counts and conversion limitations. Rebuild the files
with `tools/prepare_performance_grid.py --download`. See [the performance report](../docs/PERFORMANCE.md)
for the benchmark setup and measurements.
