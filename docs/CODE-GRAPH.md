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
graphify callers setMapNames
graphify callers frontend/src/map/motion.ts:finish --depth 2
graphify callers preview
graphify query "zoom navigation" --seed frontend/src/map/interaction.ts --depth 1 --budget 1200
```

Wheel, toolbar and overview navigation share the motion controller. The interaction layer coalesces wheel and
drag input before previewing the logical viewport. During a preview, pointer movement skips hover picking.
The map component applies name settings independently of scene overlays. See the [production measurements](PERFORMANCE.md)
for gesture boundaries, overscan and the costs of restoring a settled view.

Graphify's `callers` command reports source cross-checks where dynamic edges are missing. For example,
a call through the controller returned by `motionFor` is not fully represented in the call graph. A `tests` query can report no tests even though
`frontend/src/map/motion.test.ts` exercises the function. Confirm test coverage in source and run Vitest.
