# Code graph

[Graphify](https://github.com/Graphify-Labs/graphify) indexes the Python and TypeScript sources locally using AST
parsing. This project uses code-only extraction and clustering without model-generated community names.
The graph is a development aid; it is not part of the application bundle or its electrical network model.

From the repository root, using the installed `graphify` CLI:

```sh
graphify extract . --code-only --no-cluster --max-workers 4
graphify cluster-only . --no-label
```

Open `graphify-out/graph.html` for the interactive view. `graph.json` stores the queryable graph and
`GRAPH_REPORT.md` summarizes its communities. Generated output and caches are ignored by Git; `.graphifyignore`
excludes environments, builds, runtime data and large network assets. Rebuild after changing source files.

The initial extraction covers 174 code files and produces 2,405 nodes, 7,304 stored edge records and 110
communities. The clustering analysis reports 6,881 distinct endpoint pairs; the saved multigraph preserves
multiple relations between the same endpoints. Eight files yield no modeled symbols, including some test files.
These counts describe the code, not grid assets.

## Performance navigation

```sh
graphify chain mapInteraction mapMotion
graphify callers zoomMap
graphify callers frontend/src/map/motion.ts:finish --depth 2
graphify chain applyScene switchNames
graphify query "zoom navigation" --seed frontend/src/map/interaction.ts --depth 1 --budget 1200
```

Graph queries and source verification identify three paths that merit runtime profiling:

- `MapView.zoom` clears the current interaction and calls `zoomMap`, which commits through `showBox`. Toolbar zoom
  therefore follows a different path from the composited wheel handler.
- `mapInteraction.move` calls `motion.finish()` whenever no drag is active. Pointer movement during wheel zoom can
  interrupt the composited preview. `motion.preview` also schedules a commit after 160 ms of inactivity.
- `App` includes station and line name flags in `drawing`. `MapView` reapplies the scene whenever `drawing` changes,
  and `applyScene` clears and rebuilds highlight layers as well as switching names.

These are source-level findings, not timing measurements. Use the large public fixture and
[performance probes](PERFORMANCE.md) to measure their actual cost before and after changes.

Graphify's `callers` command reports source cross-checks where dynamic edges are missing. For example,
`motion?.finish()` is not fully represented in the call graph. A `tests` query can report no tests even though
`frontend/src/map/motion.test.ts` exercises the function. Confirm test coverage in source and run Vitest.
