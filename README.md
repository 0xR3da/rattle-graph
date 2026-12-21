![rattle-graph](assets/social-preview.png)

# rattle-graph

A proposal for formally verified graph algorithms and data structures in [Rattle](https://github.com/anthropics/rattle).

**Status:** Early design stage. There is no runnable code, compiler artifact, machine-checked proof, or release yet. `rattle-graph` is an independent project by [0xR3da](https://github.com/0xR3da), not affiliated with or endorsed by Anthropic, developed alongside sibling project [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

## Why Contracts Come First

Even standard shortest-path postconditions hide soundness bugs. If a specification checks only `dist[source] == 0`, the triangle inequality across edges, and local predecessor tightness (`dist[v] == dist[pred[v]] + w`), an unreachable zero-weight cycle `2 <-> 3` can be assigned bogus finite distances (`dist[2] = dist[3] = 5`, `pred[2] = 3`, `pred[3] = 2`) and still pass every check. See [Case 3 in examples/edge-cases.md](examples/edge-cases.md#case-3-reachable-and-unreachable-zero-weight-cycles).

Adding a strict hop-depth witness (`hops[v] == hops[pred[v]] + 1`, with `hops[source] == 0`) forces `pred` to form a well-founded tree rooted at `source`. Together with the triangle inequality and checked overflow handling, this certifies exact optimality and unreachability. Full contract proposals live in [docs/contracts.md](docs/contracts.md).

## Illustrative Call (Non-Runnable Pseudocode)

```text
// Illustrative pseudocode only (not valid or runnable Rattle syntax).
// Graph: 5 vertices, edges (0,1,4), (0,2,1), (1,3,1), (2,1,2), (2,3,5), (3,4,3)
let g = CsrGraph {
    vertex_count: 5,
    offsets: [0, 2, 3, 5, 6, 6],
    targets: [1, 2, 3, 1, 3, 4],
    weights: [4, 1, 1, 2, 5, 3],
};
let expected = dijkstra_sssp(&g, 0);
```

Expected result under the contract (not an executed run): `dist = [Some(0), Some(3), Some(1), Some(4), Some(7)]`, `pred = [None, Some(2), Some(0), Some(1), Some(3)]`, and `hops = [Some(0), Some(2), Some(1), Some(3), Some(4)]`. The route `0 -> 2 -> 1 -> 3` costs `4`, compared with `6` for `0 -> 2 -> 3`.

## Planned Features and Roadmap

- **Phase 0 (current):** Compressed sparse row (CSR) invariants, `dijkstra_sssp` and `topological_sort` contracts, edge-case catalog.
- **Phase 1:** Verified CSR builder (`is_simple` and `is_symmetric` profiles), BFS, DFS, topological sort with cycle witnesses.
- **Phase 2:** Dijkstra, Bellman-Ford with negative-cycle witnesses, connected components, Tarjan/Kosaraju SCC.
- **Phase 3:** Minimum spanning trees (Kruskal, Prim) and sparse CSR interoperability with [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

## Review, Benchmarks, and CI

- **Installation:** No package exists yet. Clone for spec review only: `git clone https://github.com/0xR3da/rattle-graph.git`.
- **Benchmarks:** None yet. Planned suites will track CSR build cost, runtime overhead, and proof-checking time on synthetic and road-like graphs once Phase 1 opens.
- **Testing and CI:** No test runner or CI workflow is active. Planned CI will run formal proof verification and exhaustive small-graph differential tests covering [examples/edge-cases.md](examples/edge-cases.md).

## Contributing and License

Contract reviews and counterexamples are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE) (2026 0xR3da).
