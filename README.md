![rattle-graph](assets/social-preview.png)

# rattle-graph

A proposal for formally verified graph algorithms and data structures in [Rattle](https://github.com/anthropics/rattle).

**Status:** Early design stage. The only code that has been run is a small Python [reference model and contract checker](#python-reference-model) for `dijkstra_sssp`. A first [native Rattle function](#first-native-milestone) is written but has not been compiled or proved. There is no machine-checked proof or release yet. `rattle-graph` is an independent project by [0xR3da](https://github.com/0xR3da), not affiliated with or endorsed by Anthropic, developed alongside sibling project [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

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

Expected result under the contract (reproduced by the Python reference model, not by any Rattle code): `dist = [Some(0), Some(3), Some(1), Some(4), Some(7)]`, `pred = [None, Some(2), Some(0), Some(1), Some(3)]`, and `hops = [Some(0), Some(2), Some(1), Some(3), Some(4)]`. The route `0 -> 2 -> 1 -> 3` costs `4`, compared with `6` for `0 -> 2 -> 3`.

## Python Reference Model

`reference/` holds an executable version of the `dijkstra_sssp` contract, meant as a test oracle for a future native Rattle implementation. It uses only the standard library and has been tested on CPython 3.11.15 and 3.14.10. Graph and result arrays must be plain `list` or `tuple` values, not subclasses. From the repository root:

```sh
python3 -m examples.dijkstra_reference       # README graph, a forged result, an overflow
python3 -m unittest discover -s tests -t .   # full test suite, about 20 seconds
```

- [`reference/dijkstra.py`](reference/dijkstra.py) validates the CSR graph, runs Dijkstra, and returns `dist`, `pred`, and `hops`, or `DistanceOverflow`.
- [`reference/checker.py`](reference/checker.py) judges any outcome against the contract without calling the model. `find_violations` returns an empty list when it accepts.

Passing tests are evidence about the graphs tested, not a proof. See [what the checker does and does not establish](docs/contracts.md#executable-reference-python).

## First Native Milestone

[native/](native) holds a CSR row-degree function in Rattle, with its contract, proofs, and tests. **None of it has been compiled or proved yet.** With a bootstrapped checkout of the pinned Rattle commit, this builds the proofs and runs the tests:

```sh
native/check.sh PATH_TO_UPSTREAM_ROOT --jobs=2
```

[docs/native-milestone.md](docs/native-milestone.md) has the requirements, what the contract does and doesn't say, and the plan for BFS, which isn't written.

## Planned Features and Roadmap

- **Phase 0 (current):** Compressed sparse row (CSR) invariants, `dijkstra_sssp` and `topological_sort` contracts, edge-case catalog, Python reference model and checker for `dijkstra_sssp`.
- **Phase 1:** Verified CSR builder (`is_simple` and `is_symmetric` profiles), BFS, DFS, topological sort with cycle witnesses.
- **Phase 2:** Dijkstra, Bellman-Ford with negative-cycle witnesses, connected components, Tarjan/Kosaraju SCC.
- **Phase 3:** Minimum spanning trees (Kruskal, Prim) and sparse CSR interoperability with [rattle-linalg](https://github.com/0xR3da/rattle-linalg).

## Review, Benchmarks, and CI

- **Installation:** No package exists yet. Clone for spec review and to run the Python reference model: `git clone https://github.com/0xR3da/rattle-graph.git`.
- **Benchmarks:** A stdlib Python reference baseline lives in [benchmarks/](benchmarks/README.md) (`python3 -m benchmarks.reference --size 256 --repeat 5`) for the existing `dijkstra_sssp` model and checker; native Rattle suites will track CSR build cost, runtime overhead, and proof-checking time on synthetic and road-like graphs once Phase 1 opens.
- **Testing and CI:** A [GitHub Actions workflow](.github/workflows/test.yml) runs the Python tests, which cover the `dijkstra_sssp` cases in [examples/edge-cases.md](examples/edge-cases.md) and compare the model with brute force on every graph in several tiny families. Planned CI will add formal proof verification and differential tests of native Rattle code.

## Contributing and License

Contract reviews and counterexamples are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the [MIT License](LICENSE) (2026 0xR3da).
