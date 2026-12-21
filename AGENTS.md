# Codebase navigation

Use the local Graphify code graph for structural questions about callers, imports and dependencies.
Build it when `graphify-out/graph.json` is missing and refresh it after source changes:

```sh
graphify extract . --code-only --no-cluster --max-workers 4
graphify cluster-only . --no-label
```

Use scoped commands such as `graphify callers zoomMap`, `graphify chain mapInteraction mapMotion`,
or `graphify query "zoom navigation" --seed frontend/src/map/interaction.ts --depth 1 --budget 1200`.
Disambiguate duplicate symbols with `FILE:NAME`.

Verify relevant edges against the source. Dynamic method calls and tests inside anonymous callbacks can be missing
from the graph. Use runtime measurements for performance conclusions. See [docs/CODE-GRAPH.md](docs/CODE-GRAPH.md).
